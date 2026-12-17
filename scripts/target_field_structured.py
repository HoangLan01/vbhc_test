"""Học span đầy đủ cạnh tranh với span khác và null, không thêm luật điền field."""
import math
from collections import Counter

import target_field_boundary as previous

FIELDS, LEARNED_FIELDS = previous.FIELDS, previous.LEARNED_FIELDS
quote_view, inference_input = previous.quote_view, previous.inference_input
score_field = previous.score_field
ARCHITECTURE = 'structured_span_v2'
MAX_SPAN_WORDS = 128
BIO_WEIGHT = .25
STRUCTURED_WEIGHT = 1.
THRESHOLD_GRID = [.01, .025, .05, .1, .2, .35, .5, .65, .8]


def encode(row, tokenizer, max_length=192, overlap=24, negative=False):
    windows = previous.encode(row, tokenizer, max_length, overlap, negative)
    for window in windows:
        positions = [p for p in window['positions'] if p is not None]
        eligible = [True]*len(FIELDS)
        if positions and not negative:
            left, right = positions[0][0], positions[-1][1]
            for h, field in enumerate(LEARNED_FIELDS, 1):
                ranges = previous.base.packet.context_spans(row['evidence'].get(field, []),row['context_refs'])
                eligible[h] = all(not (a < right and b > left) or left <= a < b <= right for a,b in ranges)
        window['structured_eligible'] = eligible
    return windows


def batch(rows, tokenizer):
    import torch
    x, labels, presence, roles = previous.batch(rows,tokenizer)
    x['structured_eligible'] = torch.tensor([r['structured_eligible'] for r in rows])
    return x, labels, presence, roles


def create_model(pretrained, train_layers=2, initial_state=None):
    network = previous.create_model(pretrained,train_layers,initial_state)
    original_forward = network.forward
    def forward(*args, structured_eligible=None, **kwargs):
        result = original_forward(*args,**kwargs)
        if structured_eligible is not None:
            result['structured_eligible'] = structured_eligible
        return result
    network.forward = forward
    return network


def infer_raw(model, tokenizer, item, max_length, overlap):
    """Lưu logits gốc để không mất tín hiệu biên do sigmoid làm tròn về0/1."""
    import torch
    proxy=dict(context_text=item['context_text'],context_refs=item['context_refs'],
        fields=dict(source_text=item['source_text'],actor_role=''),
        evidence={'source_text':item['source_refs']},human_normalized_task_text=True)
    model.eval()
    output=[]
    with torch.inference_mode():
        for row in encode(proxy,tokenizer,max_length,overlap):
            x,_,_,_=batch([row],tokenizer)
            logits=model(**x)
            output.append(dict(positions=row['positions'],bio_logits=logits['spans'][0].tolist(),
                boundary_logits=logits['boundaries'][0].tolist(),presence_logits=logits['presence'][0].tolist(),
                role=logits['role'][0].softmax(-1).tolist(),contains_focus=bool(sum(row['focus_mask']))))
    return output


def span_distribution(bio_logits, boundary_logits, presence_logit):
    """Cùng hàm điểm lúc train/decode: mọi span B I* hợp lệ và một lớp null.

    Biên quyết định cụm đầy đủ; BIO trung bình chỉ hỗ trợ nội dung, không
    phạt cộng dồn mỗi từ đuôi. Trừ log(số ứng viên) để số span tự nó không
    đẩy tổng khối xác suất về phía có field. Null có logit cố định bằng0.
    """
    import torch
    n = bio_logits.shape[0]
    starts, ends = torch.triu_indices(n, n, device=bio_logits.device)
    keep = ends-starts < MAX_SPAN_WORDS
    starts, ends = starts[keep], ends[keep]
    logs = bio_logits.log_softmax(-1)
    inside = logs[:, 2]-logs[:, 0]
    prefix = torch.cat([inside.new_zeros(1), inside.cumsum(0)])
    evidence = (prefix[ends+1]-prefix[starts]+logs[starts, 1]-logs[starts, 2])/(ends-starts+1)
    scores = (boundary_logits[starts, 0]+boundary_logits[ends, 1]+
              BIO_WEIGHT*evidence+presence_logit-math.log(max(1, len(starts))))
    logits = torch.cat([presence_logit.reshape(1)*0, scores])
    return logits, starts, ends


def supervision(tags):
    """Không suy nhãn cho unknown; nhiều cụm/vượt giới hạn vẫn học BIO/biên."""
    values = [int(v) for v in tags if int(v) != -100]
    if not values:
        return 'unknown', None
    runs = []
    for i, value in enumerate(values):
        if value > 0:
            if not runs or value == 1 or values[i-1] == 0:
                runs.append([i, i])
            else:
                runs[-1][1] = i
    if not runs:
        return 'absent', None
    if len(runs) != 1:
        return 'multiple_runs_BIO_only', None
    start, end = runs[0]
    if end-start+1 > MAX_SPAN_WORDS:
        return 'too_long_BIO_only', None
    return 'single_span', (start, end)


def supervision_summary(encoded):
    result = {}
    for h, field in enumerate(FIELDS):
        result[field] = dict(Counter(supervision(row['labels'][h])[0] if row['structured_eligible'][h]
            else 'clipped_window_BIO_only' for row in encoded))
    return result


def loss(output, labels, presence, roles, presence_weight, role_weight):
    import torch
    # Giữ focal BIO, loss biên và role; bỏ consistency max-token của v1.
    # Presence BCE không tăng trọng số dương; structured null học ô trống thật.
    from finetune_target_fields_balanced import focal_loss
    total = focal_loss(output, labels, presence, roles, torch.ones_like(presence_weight), role_weight)
    targets, known = previous.boundary_targets(labels)
    boundary_terms, structured_terms = [], []
    for h in range(1, len(FIELDS)):
        mask = known[:, h]
        if mask.any():
            truth = targets[:, h][mask]
            weight = ((len(truth)-truth.sum(0))/truth.sum(0).clamp_min(1)).clamp(1, 20)
            boundary_terms.append(torch.nn.functional.binary_cross_entropy_with_logits(
                output['boundaries'][:, h][mask], truth, pos_weight=weight))
        examples = []
        for b in range(labels.shape[0]):
            if 'structured_eligible' in output and not output['structured_eligible'][b,h]:
                continue
            kind, gold_span = supervision(labels[b, h].tolist())
            if kind not in {'absent', 'single_span'}:
                continue
            valid = known[b, h]
            logits, starts, ends = span_distribution(output['spans'][b, h][valid],
                output['boundaries'][b, h][valid], output['presence'][b, h])
            target = 0
            if gold_span is not None:
                matching = ((starts == gold_span[0]) & (ends == gold_span[1])).nonzero().flatten()
                if len(matching) != 1:
                    raise ValueError('Span TRAIN không nằm trong tập ứng viên đã định.')
                target = int(matching[0])+1
            examples.append(torch.nn.functional.cross_entropy(logits.unsqueeze(0),
                torch.tensor([target], device=logits.device)))
        if examples:
            structured_terms.append(torch.stack(examples).mean())
    if boundary_terms:
        total = total+.5*torch.stack(boundary_terms).mean()
    if structured_terms:
        total = total+STRUCTURED_WEIGHT*torch.stack(structured_terms).mean()
    return total


def best_span(raw, h, threshold):
    """Posterior của đúng span phải vượt cutoff và vượt posterior null."""
    import torch
    if not 0 < threshold < 1:
        raise ValueError('Cutoff posterior phải nằm giữa0 và1.')
    votes = {}
    for window in raw:
        for i, position in enumerate(window['positions']):
            if position is not None:
                if 'bio_logits' in window:
                    entry=(window['bio_logits'][h][i],window['boundary_logits'][h][i],window['presence_logits'][h])
                else:
                    # Chỉ tương thích fixture/cache xác suất; lượt v2 luôn lưu logits.
                    entry=([math.log(max(1e-7,p)) for p in window['probabilities'][h][i]],
                        [previous.log_odds(p) for p in window['boundaries'][h][i]],previous.log_odds(window['presence'][h]))
                votes.setdefault(tuple(position), []).append(entry)
    if not votes:
        return None
    positions, bios, boundaries, presence = [], [], [], []
    for position, entries in sorted(votes.items()):
        positions.append(position)
        # Gộp trong không gian logit/log probability, cùng tọa độ từ nguồn.
        bios.append([sum(v[0][k] for v in entries)/len(entries) for k in range(3)])
        boundaries.append([sum(v[1][k] for v in entries)/len(entries) for k in range(2)])
        presence.append(sum(v[2] for v in entries)/len(entries))
    with torch.inference_mode():
        logits, starts, ends = span_distribution(torch.tensor(bios, dtype=torch.float64),
            torch.tensor(boundaries, dtype=torch.float64), torch.tensor(sum(presence)/len(presence), dtype=torch.float64))
        probabilities = logits.softmax(0)
        index = int(probabilities[1:].argmax())+1
        confidence, null_confidence = float(probabilities[index]), float(probabilities[0])
        if confidence < threshold or confidence <= null_confidence:
            return None
        start, end = int(starts[index-1]), int(ends[index-1])
        return (confidence, -positions[start][0], -positions[end][1]), positions[start][0], positions[end][1]


def decode(item, raw, thresholds=None, supported_fields=LEARNED_FIELDS, role_classes=(0,)):
    thresholds = thresholds or {field: .5 for field in LEARNED_FIELDS}
    selected = []
    for field in supported_fields:
        h = FIELDS.index(field)
        candidate = best_span(raw, h, thresholds[field])
        if candidate:
            _, start, end = candidate
            selected.append(dict(positions=[(start, end)], tags=[[1] if i == h else [0] for i in range(4)],
                probabilities=[[[0., 1., 0.]]]*4, presence=[1.]*4,
                contains_focus=False, role=[0.]*len(previous.base.rules.ROLES)))
    selected += [dict(positions=[], tags=[[]]*4, probabilities=[[]]*4, presence=[0.]*4,
        contains_focus=w['contains_focus'], role=w['role']) for w in raw]
    return previous.base.decode(item, selected, {f:.5 for f in LEARNED_FIELDS}, supported_fields, role_classes)
