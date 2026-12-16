"""PhoBERT BIO hai đầu task/chủ thể; giữ tọa độ chữ nguồn qua tách từ và cửa sổ."""
import re
import unicodedata
from datetime import date

FIELDS = ['task_text', 'source_actor']
TAGS = ['O', 'B', 'I']


def collapse(text):
    """Khoảng trắng/NFC tương đương Unicode, giữ cả đầu/cuối cụm dấu ở nguồn."""
    parts, coordinates = [], []
    for match in re.finditer(r'\S+', text):
        if parts:
            parts.append(' ')
            coordinates.append((match.start() - 1, match.start()))
        for cluster in re.finditer(r'[^\u0300-\u036f][\u0300-\u036f]*|[\u0300-\u036f]+', match[0]):
            value = unicodedata.normalize('NFC', cluster[0])
            parts.append(value)
            coordinates.extend([(match.start()+cluster.start(), match.start()+cluster.end())]*len(value))
    return ''.join(parts), coordinates


def unique_span(text, value):
    clean, positions = collapse(text)
    needle, _ = collapse(value)
    if not needle:
        return None
    matches = list(re.finditer(re.escape(needle), clean))
    if len(matches) != 1:
        return None
    match = matches[0]
    return [positions[match.start()][0], positions[match.end() - 1][1]]


def aligned_words(text, segmenter=None):
    if segmenter is None:
        from underthesea import word_tokenize
        segmenter = lambda value: word_tokenize(value, use_token_normalize=False)
    clean, positions = collapse(text)
    cursor, result = 0, []
    for word in segmenter(clean):
        match = re.compile(r'\s+'.join(re.escape(p) for p in word.split())).search(clean, cursor)
        if match is None or clean[cursor:match.start()].strip():
            raise ValueError('Tách từ không chiếu được về nguyên văn; không đoán offset.')
        start, end = positions[match.start()][0], positions[match.end() - 1][1]
        result.append(dict(word=re.sub(r'\s+', '_', word), start=start, end=end))
        cursor = match.end()
    if clean[cursor:].strip():
        raise ValueError('Tách từ bỏ phần đuôi nguồn.')
    return result


def windows(text, tokenizer, max_length=192, overlap=24, spans=None, segmenter=None):
    """Không cắt bỏ phần đuôi; nhãn chỉ trên subtoken đầu mỗi từ như PAP_NER."""
    if max_length < 8 or overlap < 0:
        raise ValueError('Giới hạn cửa sổ không hợp lệ.')
    words = aligned_words(text, segmenter)
    pieces = [tokenizer.encode(w['word'], add_special_tokens=False) or [tokenizer.unk_token_id] for w in words]
    if any(len(p) > max_length - 2 for p in pieces):
        raise ValueError('Một từ vượt giới hạn token; cần kiểm tra nguồn.')
    first, output = 0, []
    while first < len(words):
        last, size = first, 2
        while last < len(words) and size + len(pieces[last]) <= max_length:
            size += len(pieces[last])
            last += 1
        ids, positions = [tokenizer.bos_token_id], [None]
        labels = [[] for _ in FIELDS]
        for label in labels:
            label.append(-100)
        for i in range(first, last):
            w, piece = words[i], pieces[i]
            ids.extend(piece)
            positions.extend([(w['start'], w['end'])] + [None] * (len(piece) - 1))
            for h, field in enumerate(FIELDS):
                targets = (spans or {}).get(field)
                value = -100 if targets is None else 0
                for a, b in targets or []:
                    if w['start'] < b and w['end'] > a:
                        value = 1 if i == first or i == 0 or words[i-1]['end'] <= a else 2
                        break
                labels[h].extend([value] + [-100] * (len(piece) - 1))
        ids.append(tokenizer.eos_token_id)
        positions.append(None)
        for label in labels:
            label.append(-100)
        output.append(dict(input_ids=ids, attention_mask=[1]*len(ids), positions=positions, labels=labels))
        first = last if last == len(words) else max(first + 1, last - overlap)
    return output


def decode_runs(positions, tags):
    result, current = [], None
    for pos, tag in zip(positions, tags):
        if pos is None:
            continue
        if tag == 0:
            if current:
                result.append(current)
            current = None
        elif tag == 1 or current is None:
            if current:
                result.append(current)
            current = list(pos)
        else:
            current[1] = pos[1]
    if current:
        result.append(current)
    return result


def merge_runs(runs):
    """Ghép span chồng nhau qua cửa sổ; không nối hai cụm rời bằng span giả."""
    result = []
    for start, end in sorted(set(tuple(r) for r in runs)):
        if result and start < result[-1][1]:
            result[-1][1] = max(result[-1][1], end)
        else:
            result.append([start, end])
    return result


def create_model(pretrained, train_layers=2):
    import torch
    from transformers import AutoModel

    class Extractor(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.encoder = AutoModel.from_pretrained(pretrained, local_files_only=True)
            self.dropout = torch.nn.Dropout(.1)
            self.heads = torch.nn.ModuleList([torch.nn.Linear(self.encoder.config.hidden_size, 3) for _ in FIELDS])

        def forward(self, input_ids, attention_mask):
            hidden = self.dropout(self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state)
            return torch.stack([head(hidden) for head in self.heads], dim=1)

    model = Extractor()
    layers = model.encoder.encoder.layer
    if not 0 <= train_layers <= len(layers):
        raise ValueError('Số tầng PhoBERT không hợp lệ.')
    for parameter in model.encoder.parameters():
        parameter.requires_grad = False
    if train_layers:
        for layer in layers[-train_layers:]:
            for parameter in layer.parameters():
                parameter.requires_grad = True
    return model


def rule_fields(text):
    """Đối chứng dùng đúng các regex trích trường sẵn có, không lấy helper QC holdout."""
    import task_workbench_core as rules
    values = dict(task_text=text, source_actor='', actor_role='', deadline_raw='', deadline_iso='',
                  deadline_type='', deliverable='')
    spans = {'task_text': [[0, len(text)]]} if text else {}
    for field, rx in [('source_actor', rules.ACTOR), ('deadline_raw', rules.DATE), ('deliverable', rules.PRODUCT)]:
        match = rx.search(text)
        if match:
            group = 1 if field == 'source_actor' else 0
            values[field] = match[group]
            spans[field] = [list(match.span(group))]
    raw = values['deadline_raw']
    if raw:
        values['deadline_type'] = 'trước ngày' if raw.lower().startswith('trước') else 'chậm nhất' if raw.lower().startswith('chậm nhất') else 'không rõ'
        match = re.search(r'(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?!\d)', raw)
        if match:
            try:
                values['deadline_iso'] = date(int(match[3]), int(match[2]), int(match[1])).isoformat()
            except ValueError:
                pass
    return values, spans


def project_spans(refs, spans, segments):
    result = {}
    for field, ranges in spans.items():
        projected = []
        for start, end in ranges:
            offset = 0
            for ref in refs:
                length = ref['end'] - ref['start']
                a, b = max(start, offset), min(end, offset + length)
                if a < b:
                    projected.append(dict(ref, start=ref['start']+a-offset, end=ref['start']+b-offset))
                offset += length + 1
        result[field] = projected
    return result


class Predictor:
    def __init__(self, checkpoint, root):
        import torch
        from transformers import AutoTokenizer
        import review_manifest_metadata as io
        import json
        from pathlib import Path
        self.path, self.root = Path(checkpoint), Path(root)
        self.manifest = json.loads((self.path / 'extractor_manifest.json').read_text(encoding='utf-8'))
        if self.manifest.get('scope') != 'EXTERNAL_OTA_TRANSFER_PILOT_NOT_TARGET_TRAINING':
            raise ValueError('Checkpoint không phải extractor OTA thực đã hoàn tất.')
        for name, digest in self.manifest['artifact_hashes'].items():
            if Path(name).name != name or io.sha256(self.path / name) != digest:
                raise ValueError('Checkpoint extractor khác hash.')
        self.tokenizer = AutoTokenizer.from_pretrained(self.root/self.manifest['pretrained'], use_fast=False, local_files_only=True)
        self.model = create_model(self.root/self.manifest['pretrained'], 0)
        self.model.load_state_dict(torch.load(self.path/'model.pt', map_location='cpu', weights_only=True))
        self.model.eval()

    def predict(self, text):
        import torch
        values, spans = rule_fields(text)
        encoded = windows(text, self.tokenizer, self.manifest['max_length'], self.manifest['overlap'])
        runs = {field: [] for field in FIELDS}
        with torch.inference_mode():
            for row in encoded:
                logits = self.model(**{k: torch.tensor([row[k]]) for k in ['input_ids', 'attention_mask']})[0]
                for i, field in enumerate(FIELDS):
                    runs[field].extend(decode_runs(row['positions'], logits[i].argmax(-1).tolist()))
        for field in FIELDS:
            candidates = merge_runs(runs[field])
            selected = sorted(candidates, key=lambda p: (-(p[1]-p[0]), p[0]))[:1]
            spans[field] = selected
            values[field] = '\n'.join(text[a:b] for a, b in selected)
        return values, spans, len(encoded)
