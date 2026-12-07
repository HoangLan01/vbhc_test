"""Suy luận AI cục bộ; không tải model hay gửi dữ liệu khi xử lý văn bản."""
import hashlib
import json
import math
import re
import threading
import gc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PAIRS = [('0', '0'), ('1', '0'), ('1', '1')]
PHOBERT_REVISION = '01daacda68afe13d83023d16ec647239e344a1e6'
EMBEDDING_REVISION = 'e8f8c211226b894fcb81acc59f3b34ba3efd5f42'


class AIUnavailable(RuntimeError):
    """Không thay mô hình hỏng bằng luật một cách im lặng."""


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def segment_words(text):
    from underthesea import word_tokenize
    return word_tokenize(re.sub(r'\s+', ' ', text).strip(), format='text')


def binary_metric(gold, predictions):
    if len(gold) != len(predictions):
        raise ValueError('Số nhãn và dự đoán không khớp.')
    tp = sum(g == 1 and p == 1 for g, p in zip(gold, predictions))
    fp = sum(g == 0 and p == 1 for g, p in zip(gold, predictions))
    fn = sum(g == 1 and p == 0 for g, p in zip(gold, predictions))
    tn = sum(g == 0 and p == 0 for g, p in zip(gold, predictions))
    return dict(n=len(gold), tp=tp, fp=fp, fn=fn, tn=tn,
                precision=tp/(tp+fp) if tp+fp else 0, recall=tp/(tp+fn) if tp+fn else 0,
                f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0)


def metrics_for_rows(rows):
    oracle = [r for r in rows if r['gold_task_present'] == '1']
    return dict(E1=binary_metric([int(r['gold_task_present']) for r in rows], [int(r['pred_task_present']) for r in rows]),
                E2_oracle=binary_metric([int(r['gold_commune_relevance']) for r in oracle],
                                       [int(r['pred_commune_oracle']) for r in oracle]))


def decode_probabilities(probs):
    p_task = probs[1] + probs[2]
    conditional = probs[2] / p_task if p_task > 0 else 0
    task = int(p_task >= .5)
    commune = int(conditional >= .5)
    return dict(pred_task_present=str(task), pred_commune_relevance=str(task * commune),
                pred_commune_oracle=str(commune), task_probability=p_task,
                commune_given_task_probability=conditional, probabilities=probs)


def split_source_text(text, fits):
    """Chia theo giới hạn token, giữ nguyên ký tự nguồn và không bỏ phần đuôi."""
    words = list(re.finditer(r'\S+', text))
    pending = [(0,len(words))] if words else []
    result = []
    while pending:
        first,last = pending.pop(0)
        start,end = words[first].start(),words[last-1].end()
        part = text[start:end]
        if fits(part):
            result.append(dict(text=part,start=start,end=end))
        elif last-first>1:
            mid=(first+last)//2
            pending[0:0]=[(first,mid),(mid,last)]
        else:
            raise ValueError('Một cụm ký tự nguồn vượt giới hạn PhoBERT; cần kiểm tra OCR.')
    return result


class PhoBERTDetector:
    def __init__(self, checkpoint, threads=4):
        self.path = Path(checkpoint)
        self.manifest = json.loads((self.path/'ai_manifest.json').read_text(encoding='utf-8'))
        if self.manifest.get('scope') != 'TARGET_UNIT_DETECTION_DEV_NOT_E3_E4_E5':
            raise ValueError('Checkpoint chưa được nghiệm thu cho suy luận nghiệp vụ.')
        for name, expected in self.manifest['artifact_hashes'].items():
            if sha256(self.path/name) != expected:
                raise ValueError('Artifact checkpoint sai hash.')
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        torch.set_num_threads(threads)
        self.tokenizer = AutoTokenizer.from_pretrained(self.path, use_fast=False, local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(self.path, local_files_only=True).eval()
        self.lock = threading.Lock()

    def predict(self, texts):
        import torch
        output = []
        with self.lock, torch.inference_mode():
            for text in texts:
                encoded = self.tokenizer(segment_words(text), return_tensors='pt', truncation=True,
                                         max_length=self.manifest['max_length'])
                probabilities = self.model(**encoded).logits.softmax(-1)[0].tolist()
                output.append(decode_probabilities(probabilities))
        return output


class EmbeddingEncoder:
    def __init__(self, path):
        import torch
        from sentence_transformers import SentenceTransformer
        torch.set_num_threads(4)
        self.model = SentenceTransformer(str(path), device='cpu', local_files_only=True)
        self.lock = threading.Lock()

    def encode(self, texts):
        with self.lock:
            return self.model.encode(texts, batch_size=1, normalize_embeddings=True, show_progress_bar=False).tolist()


def rank_departments(task, departments, as_of, encoder, threshold=.35, margin=.05):
    eligible = [d for d in departments if d['active'] and d['authority'] and d['valid_from']
                and d['valid_from'] <= as_of and (not d['valid_to'] or d['valid_to'] >= as_of)]
    meta = dict(method='multilingual_minilm_cosine_v1', model_revision=EMBEDDING_REVISION,
                threshold=threshold, margin=margin, score_type='cosine_similarity_not_probability', routing_as_of=as_of,
                research_status='OPERATIONAL_SUGGESTION_NOT_E4_EVALUATION')
    if not eligible:
        return dict(**meta, candidates=[], abstain=True, proposed_department_id='', reason='missing_effective_authority')
    vectors = encoder.encode([task['content']] + [d['name'] + '. ' + d['functions'] for d in eligible])
    if len(vectors) != len(eligible) + 1:
        raise ValueError('Số vector embedding không khớp.')
    def cosine(a, b):
        if len(a) != len(b) or not a or not all(math.isfinite(x) for x in a+b):
            raise ValueError('Vector embedding không hợp lệ.')
        norm = math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
        return sum(x*y for x, y in zip(a,b))/norm if norm else 0
    candidates = [dict(department_id=d['id'], name=d['name'], score=cosine(vectors[0], vectors[i+1]),
                       matched_terms=[], authority=d['authority']) for i, d in enumerate(eligible)]
    candidates.sort(key=lambda c: (-c['score'], c['department_id']))
    gap = candidates[0]['score'] - candidates[1]['score'] if len(candidates)>1 else 1
    abstain = candidates[0]['score'] < threshold or gap < margin
    return dict(**meta, candidates=candidates, abstain=abstain,
                proposed_department_id='' if abstain else candidates[0]['department_id'],
                reason='low_similarity_or_small_margin' if abstain else 'human_confirmation_required')


class LocalAI:
    def __init__(self, root=ROOT, config=None):
        self.root = Path(root)
        path = self.root/'config/ai_runtime.json'
        self.config = config if config is not None else json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
        self.detector = self.encoder = None
        self.lock = threading.Lock()
        self.inference_lock = threading.Lock()

    def status(self):
        return dict(detection=self.config.get('detection', 'rules'), routing=self.config.get('routing', 'keywords'),
                    local_only=True, checkpoint=self.config.get('checkpoint', ''),
                    field_extraction='source_rules_not_trained_extraction', scope='ASSISTED_OPERATION_NOT_GOLD')

    def get_detector(self):
        with self.lock:
            if self.detector is None:
                self.encoder = None
                gc.collect()
                try:
                    self.detector = PhoBERTDetector(self.root/self.config['checkpoint'])
                except (OSError, ValueError, ImportError, RuntimeError) as exc:
                    raise AIUnavailable('Chưa nạp được checkpoint PhoBERT cục bộ. Kiểm tra cấu hình, hash và RAM.') from exc
        return self.detector

    def analyze(self, blocks):
        with self.inference_lock:
            return self._analyze(blocks)

    def _analyze(self, blocks):
        from services import propose_tasks, fields_from_text
        if self.config.get('detection') != 'phobert':
            return dict(method='local_rules_v1', tasks=propose_tasks(blocks), metadata=self.status())
        detector = self.get_detector()
        pieces = []
        # Đơn vị suy luận là đoạn/dòng; giữ trích đoạn và vị trí trước tách từ.
        for block in blocks:
            for match in re.finditer(r'[^\n;]+', block['text']):
                fits = lambda t: len(detector.tokenizer(segment_words(t))['input_ids']) <= detector.manifest['max_length']
                for part in split_source_text(match[0], fits):
                    pieces.append(dict(text=part['text'],location=block['location'],
                                       source_start=match.start()+part['start'],source_end=match.start()+part['end']))
        predictions = detector.predict([p['text'] for p in pieces])
        if len(predictions)!=len(pieces):
            raise ValueError('Số dự đoán PhoBERT không khớp số đoạn nguồn.')
        tasks = []
        for piece, prediction in zip(pieces, predictions):
            if prediction['pred_commune_relevance'] != '1':
                continue
            task = fields_from_text(piece['text'], piece['location'])
            tasks.append(task)
        metadata = dict(**self.status(), classifier_manifest=detector.manifest,
                        prediction_units=[dict(source_location=p['location'],source_start=p['source_start'],source_end=p['source_end'], **r)
                                          for p,r in zip(pieces,predictions)],
                        classification='joint_00_10_11', no_end_to_end_accuracy_claim=True)
        return dict(method='phobert_partial_finetune_unit_v1', tasks=tasks, metadata=metadata)

    def route(self, task, departments, as_of):
        with self.inference_lock:
            return self._route(task, departments, as_of)

    def _route(self, task, departments, as_of):
        if self.config.get('routing') != 'embedding':
            from services import suggest_departments
            return suggest_departments(task, departments, as_of)
        with self.lock:
            if self.encoder is None:
                self.detector = None
                gc.collect()
                try:
                    self.encoder = EmbeddingEncoder(self.root/self.config['embedding_path'])
                except (OSError, ValueError, ImportError, RuntimeError) as exc:
                    raise AIUnavailable('Chưa nạp được mô hình embedding cục bộ. Kiểm tra file và RAM.') from exc
        return rank_departments(task, departments, as_of, self.encoder,
                                self.config.get('similarity_threshold', .35), self.config.get('similarity_margin', .05))
