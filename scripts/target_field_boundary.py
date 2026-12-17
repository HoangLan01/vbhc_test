"""Head field có phần dư, biên độc lập và decoder span so với phương án trống.

Phiên bản nghiên cứu tùy chọn; không đổi hành vi checkpoint BIO cũ.
"""
import math

import target_field_model as base

FIELDS, LEARNED_FIELDS = base.FIELDS, base.LEARNED_FIELDS
encode, quote_view, inference_input = base.encode, base.quote_view, base.inference_input
score_field = base.score_field
ARCHITECTURE = 'boundary_joint_v1'
MAX_SPAN_WORDS = 128


def batch(rows, tokenizer):
    import torch
    x, labels, presence, roles = base.batch(rows, tokenizer)
    width = x['input_ids'].shape[1]
    x['word_mask'] = torch.tensor([[p is not None for p in r['positions']]+[False]*(width-len(r['positions'])) for r in rows])
    return x, labels, presence, roles


def create_model(pretrained, train_layers=2, initial_state=None):
    import torch
    # Nhận warm-start OTA hoặc state đầy đủ của đúng kiến trúc mới.
    prefixes = ('field_adapters.', 'boundary_heads.', 'token_presence_head.')
    is_boundary = initial_state is not None and any(k.startswith(prefixes) for k in initial_state)
    inherited = {k: v for k, v in initial_state.items() if not k.startswith(prefixes)} if is_boundary else initial_state
    old = base.create_model(pretrained, train_layers, inherited)

    class BoundaryExtractor(torch.nn.Module):
        def __init__(self):
            super().__init__()
            for name in ['encoder', 'dropout', 'heads', 'focus_embedding', 'presence_head', 'role_head']:
                setattr(self, name, getattr(old, name))
            width = self.encoder.config.hidden_size
            self.field_adapters = torch.nn.ModuleList([
                torch.nn.Sequential(torch.nn.Linear(width, width//2), torch.nn.GELU(),
                                    torch.nn.Linear(width//2, 3)) for _ in FIELDS])
            self.boundary_heads = torch.nn.ModuleList([torch.nn.Linear(width, 2) for _ in FIELDS])
            self.token_presence_head = torch.nn.Linear(width, len(FIELDS))
            # Giữ logits BIO/presence kế thừa ở thời điểm khởi tạo.
            for head in [a[-1] for a in self.field_adapters]+[self.token_presence_head]:
                torch.nn.init.zeros_(head.weight)
                torch.nn.init.zeros_(head.bias)

        def forward(self, input_ids, attention_mask, focus_mask, word_mask):
            embedded = self.encoder.get_input_embeddings()(input_ids)+self.focus_embedding(focus_mask)
            hidden = self.encoder(inputs_embeds=embedded, attention_mask=attention_mask).last_hidden_state
            focus = (focus_mask*attention_mask).unsqueeze(-1)
            pooled = (hidden*focus).sum(1)/focus.sum(1).clamp_min(1)
            mask = (word_mask.bool() & attention_mask.bool()).unsqueeze(-1)
            mean = (hidden*mask).sum(1)/mask.sum(1).clamp_min(1)
            maximum = hidden.masked_fill(~mask, -1e4).amax(1)
            maximum = torch.where(mask.any(1), maximum, torch.zeros_like(maximum))
            features = self.dropout(hidden)
            return dict(spans=torch.stack([head(features)+adapter(features)
                        for head, adapter in zip(self.heads, self.field_adapters)], 1),
                boundaries=torch.stack([head(features) for head in self.boundary_heads], 1),
                presence=self.presence_head(self.dropout(torch.cat([pooled, mean], -1)))+
                         self.token_presence_head(self.dropout(maximum)),
                role=self.role_head(self.dropout(pooled)))

    model = BoundaryExtractor()
    if is_boundary:
        model.load_state_dict(initial_state, strict=True)
    return model


def boundary_targets(labels):
    """Biên trên subtoken đầu; bỏ qua padding/subtoken phụ và nhãn unknown."""
    import torch
    target = torch.zeros((*labels.shape, 2), device=labels.device)
    known = labels != -100
    for b in range(labels.shape[0]):
        for h in range(labels.shape[1]):
            indices = known[b, h].nonzero().flatten().tolist()
            for j, token in enumerate(indices):
                value = labels[b, h, token].item()
                previous = labels[b, h, indices[j-1]].item() if j else 0
                following = labels[b, h, indices[j+1]].item() if j+1 < len(indices) else 0
                target[b, h, token, 0] = float(value == 1 or value == 2 and previous == 0)
                target[b, h, token, 1] = float(value > 0 and following != 2)
    return target, known


def loss(output, labels, presence, roles, presence_weight, role_weight):
    import torch
    from finetune_target_fields_balanced import focal_loss
    total = focal_loss(output, labels, presence, roles, presence_weight, role_weight)
    targets, known = boundary_targets(labels)
    terms = []
    for h in range(1, len(FIELDS)):
        mask = known[:, h]
        if mask.any():
            truth = targets[:, h][mask]
            positives = truth.sum(0)
            weight = ((len(truth)-positives)/positives.clamp_min(1)).clamp(1, 20)
            terms.append(torch.nn.functional.binary_cross_entropy_with_logits(
                output['boundaries'][:, h][mask], truth, pos_weight=weight))
    if terms:
        total = total+.5*torch.stack(terms).mean()
    # Presence và BIO cùng nhận gradient; không biến unit âm thành field absence.
    linked = []
    for h in range(1, len(FIELDS)):
        for b in range(labels.shape[0]):
            mask = known[b, h]
            if presence[b, h] != -100 and mask.any():
                token_probability = (1-output['spans'][b, h, mask].softmax(-1)[:, 0]).amax()
                linked.append((output['presence'][b, h].sigmoid()-token_probability).square())
    return total+.1*torch.stack(linked).mean() if linked else total


def infer_raw(model, tokenizer, item, max_length, overlap):
    import torch
    proxy = dict(context_text=item['context_text'], context_refs=item['context_refs'],
        fields=dict(source_text=item['source_text'], actor_role=''),
        evidence={'source_text': item['source_refs']}, human_normalized_task_text=True)
    model.eval()
    output = []
    with torch.inference_mode():
        for row in encode(proxy, tokenizer, max_length, overlap):
            x, _, _, _ = batch([row], tokenizer)
            logits = model(**x)
            output.append(dict(positions=row['positions'], probabilities=logits['spans'][0].softmax(-1).tolist(),
                boundaries=logits['boundaries'][0].sigmoid().tolist(),
                presence=logits['presence'][0].sigmoid().tolist(), role=logits['role'][0].softmax(-1).tolist(),
                contains_focus=bool(sum(row['focus_mask']))))
    return output


def log_odds(probability):
    p = min(1-1e-7, max(1e-7, probability))
    return math.log(p/(1-p))


def best_span(raw, h, threshold):
    """Ghép xác suất cùng từ qua cửa sổ rồi xét đường B I* so với all-O.

    Điểm = log likelihood BIO tương đối + 1/2 log odds mỗi biên
    + log odds presence trung bình trên span. Threshold là prior cutoff,
    không phải gate cứng lọc bỏ cả cửa sổ. Hệ số cố định trước train.
    """
    words = {}
    for window in raw:
        for i, position in enumerate(window['positions']):
            if position is not None:
                words.setdefault(tuple(position), []).append((window['probabilities'][h][i],
                    window['boundaries'][h][i], window['presence'][h]))
    tokens = []
    for position, votes in sorted(words.items()):
        tokens.append((position, [sum(v[0][k] for v in votes)/len(votes) for k in range(3)],
            [sum(v[1][k] for v in votes)/len(votes) for k in range(2)],
            sum(v[2] for v in votes)/len(votes)))
    best = None
    for start in range(len(tokens)):
        accumulated = presence_sum = 0.
        for end in range(start, min(len(tokens), start+MAX_SPAN_WORDS)):
            position, probs, boundaries, presence = tokens[end]
            accumulated += math.log(max(1e-7, probs[1 if end == start else 2])/max(1e-7, probs[0]))
            presence_sum += presence
            score = (accumulated+.5*(log_odds(tokens[start][2][0])+log_odds(boundaries[1]))+
                     log_odds(presence_sum/(end-start+1))-log_odds(threshold))
            candidate = (score, -tokens[start][0][0], -position[1])
            if score > 0 and (best is None or candidate > best[0]):
                best = candidate, tokens[start][0][0], position[1]
    return best


def decode(item, raw, thresholds=None, supported_fields=LEARNED_FIELDS, role_classes=(0,)):
    thresholds = thresholds or {field: .5 for field in LEARNED_FIELDS}
    # Tái dùng phần chiếu nguồn/chuẩn hóa/role của decoder cũ.
    # Mỗi span đã chọn trở thành một run duy nhất, không chọn lại ranh giới.
    selected = []
    for field in supported_fields:
        h = FIELDS.index(field)
        candidate = best_span(raw, h, thresholds[field])
        if candidate:
            _, start, end = candidate
            selected.append(dict(positions=[(start, end)], tags=[[1] if i == h else [0] for i in range(4)],
                probabilities=[[[0., 1., 0.]]] * 4, presence=[1.]*4,
                contains_focus=False, role=[0.]*len(base.rules.ROLES)))
    selected += [dict(positions=[], tags=[[]]*4, probabilities=[[]]*4, presence=[0.]*4,
        contains_focus=w['contains_focus'], role=w['role']) for w in raw]
    return base.decode(item, selected, {field: .5 for field in LEARNED_FIELDS}, supported_fields, role_classes)
