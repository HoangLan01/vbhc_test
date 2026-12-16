"""Extractor đích có focus task, bốn đầu BIO, kiểm soát trường vắng và vai trò."""
import math
import re
import copy

import task_extraction_model as source
import target_field_packet as packet
import target_field_rules as rules

FIELDS = ['task_text', 'source_actor', 'deadline_raw', 'deliverable']
LEARNED_FIELDS = FIELDS[1:]


def quote_view(row):
    """Giao thức quote oracle: context hiển thị vẫn lưu ở gói, model chỉ đọc quote."""
    result = copy.deepcopy(row)
    result['context_text'] = row['fields']['source_text']
    result['context_refs'] = copy.deepcopy(row['evidence']['source_text'])
    if sum(r['end']-r['start'] for r in result['context_refs'])+max(0,len(result['context_refs'])-1) != len(result['context_text']):
        raise ValueError('Quote oracle khác độ dài các span nguồn.')
    for field in LEARNED_FIELDS:
        packet.context_spans(row['evidence'].get(field, []),result['context_refs'])
    return result


def encode(row, tokenizer, max_length=192, overlap=24, negative=False):
    text, context = row['context_text'], row['context_refs']
    alignment_mode = 'underthesea_exact_NFC_mapping'
    try:
        words = source.aligned_words(text)
    except ValueError:
        # Một số block PDF có ký tự định dạng/ghép chữ mà underthesea tự đổi.
        # Tách theo khoảng trắng nguyên văn thay vì đoán/sửa tọa độ hay bỏ task.
        # Mọi ký tự nguồn và nhãn được giữ; ghi rõ mode để tái lập/đếm chất lượng.
        words = [dict(word=match[0], start=match.start(), end=match.end()) for match in re.finditer(r'\S+', text)]
        alignment_mode = 'raw_whitespace_words_preserve_source_fallback'
    pieces = [tokenizer.encode(w['word'], add_special_tokens=False) or [tokenizer.unk_token_id] for w in words]
    if any(len(p) > max_length-2 for p in pieces) or max_length < 8 or overlap < 0:
        raise ValueError('Cửa sổ không chứa được một từ nguồn.')
    focus = [] if negative else packet.context_spans(row['evidence']['source_text'], context)
    ranges = {field: ([] if field == 'task_text' else None) if negative else
              (packet.context_spans(row['evidence'].get(field, []), context)
               if field != 'task_text' or not row.get('human_normalized_task_text') else None) for field in FIELDS}
    role = -100 if negative else rules.ROLES.index(row['fields']['actor_role'])
    first, result = 0, []
    while first < len(words):
        last, length = first, 2
        while last < len(words) and length+len(pieces[last]) <= max_length:
            length += len(pieces[last])
            last += 1
        ids, positions, focused = [tokenizer.bos_token_id], [None], [0]
        labels = [[-100] for _ in FIELDS]
        for i in range(first, last):
            w, sub = words[i], pieces[i]
            ids += sub
            positions += [(w['start'], w['end'])]+[None]*(len(sub)-1)
            inside = int(any(w['start'] < b and w['end'] > a for a, b in focus))
            focused += [inside]*len(sub)
            for h, field in enumerate(FIELDS):
                value = -100 if ranges[field] is None else 0
                for a, b in ranges[field] or []:
                    if w['start'] < b and w['end'] > a:
                        value = 1 if i == first or i == 0 or words[i-1]['end'] <= a else 2
                        break
                labels[h] += [value]+[-100]*(len(sub)-1)
        ids += [tokenizer.eos_token_id]
        positions += [None]
        focused += [0]
        for tags in labels:
            tags.append(-100)
        result.append(dict(input_ids=ids, attention_mask=[1]*len(ids), focus_mask=focused, positions=positions,
            labels=labels, presence=[-100 if ranges[f] is None else int(any(t > 0 for t in labels[h])) for h, f in enumerate(FIELDS)],
            role_label=role if any(focused) else -100, alignment_mode=alignment_mode))
        first = last if last == len(words) else max(first+1, last-overlap)
    return result


def create_model(pretrained, train_layers=2, initial_state=None):
    import torch
    old = source.create_model(pretrained, train_layers)

    class TargetExtractor(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.encoder = old.encoder
            width = self.encoder.config.hidden_size
            self.dropout = torch.nn.Dropout(.1)
            self.heads = torch.nn.ModuleList(list(old.heads)+[torch.nn.Linear(width, 3) for _ in range(2)])
            self.focus_embedding = torch.nn.Embedding(2, width)
            torch.nn.init.zeros_(self.focus_embedding.weight)
            self.presence_head = torch.nn.Linear(2*width, len(FIELDS))
            self.role_head = torch.nn.Linear(width, len(rules.ROLES))

        def forward(self, input_ids, attention_mask, focus_mask):
            embedded = self.encoder.get_input_embeddings()(input_ids)+self.focus_embedding(focus_mask)
            hidden = self.encoder(inputs_embeds=embedded, attention_mask=attention_mask).last_hidden_state
            focus_weight = (focus_mask*attention_mask).unsqueeze(-1)
            pooled = (hidden*focus_weight).sum(1)/focus_weight.sum(1).clamp_min(1)
            mask = attention_mask.unsqueeze(-1)
            global_pool = (hidden*mask).sum(1)/mask.sum(1).clamp_min(1)
            return dict(spans=torch.stack([head(self.dropout(hidden)) for head in self.heads], dim=1),
                presence=self.presence_head(self.dropout(torch.cat([pooled, global_pool], dim=-1))),
                role=self.role_head(self.dropout(pooled)))

    model = TargetExtractor()
    if initial_state is not None:
        status = model.load_state_dict(initial_state, strict=False)
        allowed = {name for name in model.state_dict() if name.startswith(('heads.2.', 'heads.3.',
                   'focus_embedding.', 'presence_head.', 'role_head.'))}
        if status.unexpected_keys or not set(status.missing_keys).issubset(allowed):
            raise ValueError('Checkpoint khởi tạo không tương thích; không huấn luyện từ random mà không thông báo.')
    return model


def batch(rows, tokenizer):
    import torch
    width = max(len(r['input_ids']) for r in rows)
    x = {key: torch.tensor([r[key]+[tokenizer.pad_token_id if key == 'input_ids' else 0]*(width-len(r[key]))
         for r in rows]) for key in ['input_ids', 'attention_mask', 'focus_mask']}
    labels = torch.tensor([[tags+[-100]*(width-len(tags)) for tags in r['labels']] for r in rows])
    return x, labels, torch.tensor([r['presence'] for r in rows]), torch.tensor([r['role_label'] for r in rows])


def loss(output, labels, presence, roles, span_weights=None, presence_weight=None, role_weight=None):
    import torch
    span_loss = output['spans'].sum()*0
    for h in range(len(FIELDS)):
        target = labels[:, h].reshape(-1)
        if (target != -100).any():
            span_loss += (.2 if h == 0 else 1.)*torch.nn.functional.cross_entropy(
                output['spans'][:, h].reshape(-1, 3), target,
                weight=span_weights[h] if span_weights is not None else torch.tensor([.2,1.,1.],device=labels.device))
    known = presence != -100
    presence_losses = torch.nn.functional.binary_cross_entropy_with_logits(output['presence'], presence.clamp_min(0).float(),
        pos_weight=presence_weight, reduction='none')
    presence_loss = presence_losses[known].mean() if known.any() else span_loss*0
    known_role = roles != -100
    role_loss = torch.nn.functional.cross_entropy(output['role'][known_role], roles[known_role],weight=role_weight) if known_role.any() else span_loss*0
    return span_loss/3.2 + .5*presence_loss + .25*role_loss


def inference_input(row):
    """Không truyền trường đáp án vào predictor dù DEV row chứa chúng để chấm."""
    return dict(task_id=row['task_id'], document_id=row['document_id'], context_text=row['context_text'],
        context_refs=row['context_refs'], source_text=row['fields']['source_text'],
        source_refs=row['evidence']['source_text'])


def infer_raw(model, tokenizer, item, max_length, overlap):
    import torch
    # Encoder chỉ nhận context và focus của quote, mọi field label đều unknown.
    proxy = dict(context_text=item['context_text'], context_refs=item['context_refs'],
        fields=dict(source_text=item['source_text'], actor_role=''),
        evidence={'source_text': item['source_refs']}, human_normalized_task_text=True)
    encoded = encode(proxy, tokenizer, max_length, overlap)
    output = []
    model.eval()
    with torch.inference_mode():
        for row in encoded:
            x, _, _, _ = batch([row], tokenizer)
            logits = model(**x)
            output.append(dict(positions=row['positions'], tags=logits['spans'][0].argmax(-1).tolist(),
                probabilities=logits['spans'][0].softmax(-1).tolist(),
                presence=logits['presence'][0].sigmoid().tolist(), role=logits['role'][0].softmax(-1).tolist(),
                contains_focus=bool(sum(row['focus_mask']))))
    return output


def decode(item, raw, thresholds=None, supported_fields=LEARNED_FIELDS, role_classes=(0,)):
    thresholds = thresholds or {field: .5 for field in LEARNED_FIELDS}
    values = dict(task_text=item['source_text'], source_actor='', deadline_raw='', deadline_iso='',
                  deadline_type='', deliverable='', actor_role='')
    evidence = {'task_text': item['source_refs']}
    selected_ranges = {}
    for field in LEARNED_FIELDS:
        if field not in supported_fields:
            continue
        h, candidates = FIELDS.index(field), []
        for window in raw:
            if window['presence'][h] < thresholds[field]:
                continue
            for start, end in source.decode_runs(window['positions'], window['tags'][h]):
                scores = [max(probs[1:]) for pos, probs in zip(window['positions'], window['probabilities'][h])
                          if pos is not None and pos[0] < end and pos[1] > start]
                confidence = sum(scores)/len(scores) if scores else 0.
                candidates.append((confidence, start, end))
        if candidates:
            _, start, end = sorted(candidates, key=lambda p: (-p[0], p[1], p[2]))[0]
            selected_ranges[field] = [[start, end]]
    evidence.update(source.project_spans(item['context_refs'], selected_ranges, {}))
    for field, refs in evidence.items():
        # Chiếu ngược bằng context thay vì đọc source/gold ngoài API whitelist.
        ranges = packet.context_spans(refs, item['context_refs'])
        values[field] = '\n'.join(item['context_text'][a:b] for a, b in ranges)
    values['deadline_type'], values['deadline_iso'] = rules.normalize_deadline(values['deadline_raw'])
    roles = [window['role'] for window in raw if window['contains_focus']]
    if roles and values['source_actor']:
        probabilities = [sum(p[k] for p in roles)/len(roles) for k in range(len(rules.ROLES))]
        key = max(role_classes, key=lambda k: probabilities[k])
        if probabilities[key] >= .5:
            values['actor_role'] = rules.ROLES[key]
    return dict(task_id=item['task_id'], document_id=item['document_id'], **values, evidence=evidence)


def score_field(gold, predictions, field):
    """Không để EM nhiều ô trống che mất thất bại trên trường có nội dung."""
    from evaluate_task_gold import normalize, char_span, prf
    correct = nonempty = nonempty_correct = absent = absent_correct = tp = fp = fn = 0
    for row, prediction in zip(gold, predictions):
        expected, predicted = row['fields'][field], prediction[field]
        ok = normalize(expected) == normalize(predicted)
        correct += ok
        if expected:
            nonempty += 1
            nonempty_correct += ok
        else:
            absent += 1
            absent_correct += not bool(predicted)
        g = char_span(row['evidence'].get(field, []))
        p = char_span(prediction['evidence'].get(field, []))
        tp += len(g & p)
        fp += len(p-g)
        fn += len(g-p)
    spans = prf(tp, fp, fn)
    score = .5*spans['f1']+.25*(nonempty_correct/nonempty if nonempty else 0)+.25*(absent_correct/absent if absent else 0)
    return dict(n=len(gold), gold_nonempty=nonempty, exact_match=correct/len(gold) if gold else 0,
        exact_match_nonempty=nonempty_correct/nonempty if nonempty else None,
        absence_accuracy=absent_correct/absent if absent else None, character_span=spans, selection_score=score)
