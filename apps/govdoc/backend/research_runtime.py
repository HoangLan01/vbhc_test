"""Adapter thử nghiệm cục bộ: PhoBERT structured và routing hybrid theo task.

Không đọc nhãn/corpus hoặc chạy trainer; dùng API suy luận đã khóa của nghiên cứu.
"""
import copy
import gc
import hashlib
import json
import re
import sys
import threading
import time
from pathlib import Path

from ai_runtime import (AIUnavailable, EmbeddingEncoder, LocalAI, PhoBERTDetector, PHOBERT_REVISION, ROOT,
                        decode_probabilities, segment_words, sha256)

# Model chọn bằng group-CV trên TRAIN+DEV (scripts/cv_unit_detection.py final).
# ai_runtime.py bị khóa hash bởi E5/holdout nên phần hỗ trợ model mới nằm ở đây.
GROUPCV_SCOPE = 'TARGET_UNIT_DETECTION_GROUPCV_NOT_E3_E4_E5'


def decode_with_thresholds(probs, thresholds):
    """Giải mã 3 lớp như lúc chọn/chấm (>=): p_task và p(commune | task)."""
    p_task = probs[1] + probs[2]
    conditional = probs[2] / p_task if p_task > 0 else 0
    task = int(p_task >= thresholds['task'])
    commune = int(conditional >= thresholds['commune_conditional'])
    return dict(pred_task_present=str(task), pred_commune_relevance=str(task * commune),
                pred_commune_oracle=str(commune), task_probability=p_task,
                commune_given_task_probability=conditional, probabilities=probs)


def validate_groupcv_manifest(manifest, checkpoint, expected_manifest_sha256=''):
    """Chỉ nhận checkpoint final đã hoàn tất, không dùng test/holdout, ngưỡng hợp lệ."""
    checkpoint = Path(checkpoint)
    if manifest.get('scope') != GROUPCV_SCOPE:
        raise ValueError('Checkpoint không phải model group-CV đã chốt.')
    if manifest.get('base_revision') != PHOBERT_REVISION:
        raise ValueError('Checkpoint dùng PhoBERT khác phiên bản đã khóa.')
    if manifest.get('test_used') is not False or manifest.get('holdout_used') is not False:
        raise ValueError('Checkpoint phải được huấn luyện không dùng test/holdout.')
    thresholds = manifest.get('thresholds')
    if (not isinstance(thresholds, dict) or set(thresholds) != {'task', 'commune_conditional'}
            or not all(isinstance(v, (int, float)) and 0 < v < 1 for v in thresholds.values())):
        raise ValueError('Ngưỡng trong manifest không hợp lệ.')
    amendment = manifest.get('threshold_amendment')
    if amendment and (amendment.get('field') != 'task' or amendment.get('to_value') != thresholds['task']
                      or not amendment.get('decided_before_holdout_second_evaluation')):
        raise ValueError('Ghi nhận sửa ngưỡng không khớp ngưỡng đang dùng.')
    completion = json.loads((checkpoint.parent / 'completion.json').read_text(encoding='utf-8'))
    if completion.get('status') != 'complete' or Path(completion.get('checkpoint', '')).parts[-2:] != checkpoint.parts[-2:]:
        raise ValueError('Lượt huấn luyện final chưa hoàn tất.')
    if expected_manifest_sha256 and sha256(checkpoint / 'ai_manifest.json') != expected_manifest_sha256:
        raise ValueError('Manifest checkpoint khác hash đã ghim trong cấu hình.')
    return dict(thresholds)


class GroupCVDetector(PhoBERTDetector):
    """Detector group-CV: kiểm hash, đọc ngưỡng từ manifest thay vì cố định 0,5/0,5."""

    def __init__(self, checkpoint, threads=4, expected_manifest_sha256=''):
        self.path = Path(checkpoint)
        self.manifest = json.loads((self.path / 'ai_manifest.json').read_text(encoding='utf-8'))
        self.thresholds = validate_groupcv_manifest(self.manifest, self.path, expected_manifest_sha256)
        for name, expected in self.manifest['artifact_hashes'].items():
            if sha256(self.path / name) != expected:
                raise ValueError('Artifact checkpoint sai hash.')
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        torch.set_num_threads(threads)
        self.tokenizer = AutoTokenizer.from_pretrained(self.path, use_fast=False, local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(self.path, local_files_only=True).eval()
        self.lock = threading.Lock()

    def decode(self, probs):
        return decode_with_thresholds(probs, self.thresholds)

    def predict(self, texts):
        import torch
        output = []
        with self.lock, torch.inference_mode():
            for text in texts:
                encoded = self.tokenizer(segment_words(text), return_tensors='pt', truncation=True,
                                         max_length=self.manifest['max_length'])
                output.append(self.decode(self.model(**encoded).logits.softmax(-1)[0].tolist()))
        return output


def research_modules():
    """Chỉ nạp phụ thuộc nghiên cứu khi người vận hành chọn chế độ thử."""
    scripts = str(ROOT / 'scripts')
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import e5_pipeline
    import target_field_structured
    import task_routing_model
    return e5_pipeline, target_field_structured, task_routing_model


def local_path(root, value):
    path = (root / value).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('Đường dẫn adapter phải nằm trong workspace.')
    return path


def report(progress, phase, done, total):
    """Báo tiến độ cho giao diện; lỗi hiển thị không được làm hỏng suy luận."""
    if progress:
        try:
            progress(phase, done, total)
        except Exception:
            pass


def predict_detector_batch(detector, texts, batch_size=8, progress=None):
    """Chạy nhiều đoạn mỗi lượt CPU, giữ thứ tự, giới hạn token và ngưỡng của checkpoint."""
    if not isinstance(detector, PhoBERTDetector):
        result = detector.predict(texts)
        report(progress, 'detection', len(texts), len(texts))
        return result
    import torch
    decode = getattr(detector, 'decode', decode_probabilities)
    rows = [detector.tokenizer(segment_words(text), truncation=True,
        max_length=detector.manifest['max_length']) for text in texts]
    # Ghép các đoạn có độ dài gần nhau để giảm số token đệm.
    order = sorted(range(len(rows)), key=lambda i: len(rows[i]['input_ids']))
    output = [None] * len(rows)
    report(progress, 'detection', 0, len(rows))
    with detector.lock, torch.inference_mode():
        for start in range(0, len(order), batch_size):
            indices = order[start:start + batch_size]
            batch = detector.tokenizer.pad([rows[i] for i in indices], return_tensors='pt')
            probabilities = detector.model(**batch).logits.softmax(-1).tolist()
            for index, values in zip(indices, probabilities, strict=True):
                output[index] = decode(values)
            report(progress, 'detection', min(start + batch_size, len(order)), len(order))
    return output


class StructuredExtractor:
    def __init__(self, root, checkpoint):
        self.path = local_path(root, checkpoint)
        self.metadata = json.loads((self.path / 'target_extractor_manifest.json').read_text(encoding='utf-8'))
        completion = json.loads((self.path.parent / 'completion.json').read_text(encoding='utf-8'))
        if self.metadata.get('architecture') != 'structured_span_v2' or completion.get('status') != 'complete':
            raise ValueError('Cần checkpoint structured_span_v2 đã hoàn tất.')
        # Kiểm trọng số/manifest/code, không phụ thuộc sự tồn tại của nhãn huấn luyện.
        outputs = {str(Path(k)): v for k, v in completion['outputs'].items()}
        self.model_sha256 = sha256(self.path / 'model.pt')
        self.manifest_sha256 = sha256(self.path / 'target_extractor_manifest.json')
        for name, actual in [('model.pt', self.model_sha256),
                             ('target_extractor_manifest.json', self.manifest_sha256)]:
            key = str(Path('checkpoint') / name)
            if outputs.get(key) != actual:
                raise ValueError('Checkpoint trích trường khác hash đã lưu.')
        for name, digest in self.metadata['source_hashes'].items():
            if Path(name).parts[0] in {'scripts', 'models'} and sha256(local_path(root, name)) != digest:
                raise ValueError('Mã suy luận khác phiên bản checkpoint.')
        _, self.api, _ = research_modules()
        import torch
        from transformers import AutoTokenizer
        torch.set_num_threads(4)
        pretrained = local_path(root, self.metadata['pretrained'])
        self.tokenizer = AutoTokenizer.from_pretrained(pretrained, use_fast=False, local_files_only=True)
        self.model = self.api.create_model(pretrained, 0,
            torch.load(self.path / 'model.pt', map_location='cpu', weights_only=True)).eval()

    def predict(self, item):
        raw = self.api.infer_raw(self.model, self.tokenizer, item,
            self.metadata['max_length'], self.metadata['overlap'])
        return self.api.decode(item, raw, self.metadata['thresholds'],
            self.api.LEARNED_FIELDS, self.metadata['role_classes'])

    def provenance(self):
        return dict(architecture='structured_span_v2', manifest_sha256=self.manifest_sha256,
            model_sha256=self.model_sha256, thresholds=self.metadata['thresholds'])


class ResearchAI(LocalAI):
    def __init__(self, root=ROOT, config=None):
        root = Path(root).resolve()
        if config is None:
            config = json.loads((root / 'config/ai_research_runtime.json').read_text(encoding='utf-8'))
        super().__init__(root, config)
        self.extractor = None

    def status(self):
        return dict(super().status(), pipeline='research_trial', routing='hybrid',
            field_extraction='structured_span_v2', extractor_checkpoint=self.config.get('extractor', ''),
            detector_scope=self.detector_scope(), background_analysis=True,
            human_confirmation_required=True)

    def detector_scope(self):
        """Đọc scope từ manifest (không nạp model) để chọn đúng cách giải mã."""
        try:
            path = local_path(self.root, self.config['checkpoint']) / 'ai_manifest.json'
            return json.loads(path.read_text(encoding='utf-8')).get('scope', '')
        except (OSError, ValueError, KeyError):
            return ''

    def read_document(self, path, ocr=False):
        """PDF giữ block/tọa độ như E5; OCR chỉ khi người tiếp nhận đã chọn."""
        from services import read_document
        if path.suffix != '.pdf':
            return read_document(path, ocr)
        import pymupdf
        if ocr:
            parser, _, _ = research_modules()
            with pymupdf.open(path) as pdf:
                if len(pdf) > 500:
                    raise ValueError('Tài liệu vượt giới hạn 500 trang.')
            segments, _ = parser.parse_pdf(path, 'OPERATIONAL_SOURCE')
            return [dict(location=s['source_location'], text=s['segment_text'], method=s['source_method']) for s in segments]
        blocks = []
        with pymupdf.open(path) as pdf:
            if len(pdf) > 500:
                raise ValueError('Tài liệu vượt giới hạn 500 trang.')
            for ip, page in enumerate(pdf, 1):
                rows = [(b[1], b[0], re.sub(r'\s+', ' ', b[4].strip())) for b in page.get_text('blocks')
                    if len(b) >= 5 and isinstance(b[4], str) and b[4].strip()]
                rows.sort(key=lambda b: (round(b[0] / 8), b[1]))
                blocks.extend(dict(location=f'page:{ip}/block:{ib}', text=text, method='native')
                    for ib, (_, _, text) in enumerate(rows, 1))
        return blocks

    def get_detector(self):
        self.extractor = None
        gc.collect()
        if self.detector is not None or self.detector_scope() != GROUPCV_SCOPE:
            return super().get_detector()
        with self.lock:
            if self.detector is None:
                self.encoder = None
                gc.collect()
                try:
                    self.detector = GroupCVDetector(local_path(self.root, self.config['checkpoint']),
                        self.config.get('threads', 4), self.config.get('checkpoint_manifest_sha256', ''))
                except (OSError, ValueError, ImportError, RuntimeError, KeyError) as exc:
                    raise AIUnavailable('Chưa nạp được checkpoint PhoBERT group-CV. Kiểm tra cấu hình, hash và RAM.') from exc
        return self.detector

    def get_extractor(self):
        self.detector = self.encoder = None
        gc.collect()
        if self.extractor is None:
            self.extractor = StructuredExtractor(self.root, self.config['extractor'])
        return self.extractor

    def analyze_document(self, blocks, document_id, progress=None):
        report(progress, 'waiting_model', 0, 0)
        with self.inference_lock:
            return self._analyze(blocks, document_id, progress)

    def _analyze(self, blocks, document_id='OPERATIONAL_SOURCE', progress=None):
        started = time.monotonic()
        try:
            parser, _, _ = research_modules()
            segments = [dict(document_id=document_id, segment_id=f'OPBLOCK_{i}',
                source_location=b['location'], segment_text=b['text'],
                source_method=b.get('method', 'text')) for i, b in enumerate(blocks)]
            report(progress, 'loading_detector', 0, 0)
            detector = self.get_detector()
            pieces = parser.detection_pieces(segments, detector)
            labels = predict_detector_batch(detector, [p['text'] for p in pieces], progress=progress)
            if len(labels) != len(pieces):
                raise ValueError('Detector trả thiếu kết quả.')
            classifier = copy.deepcopy(detector.manifest)
            # Detector cũ giải mã cố định 0,5/0,5; detector group-CV mang ngưỡng của manifest.
            thresholds = dict(getattr(detector, 'thresholds', None) or dict(task=.5, commune_conditional=.5))
            accepted = [p for p, label in zip(pieces, labels) if label['pred_commune_relevance'] == '1']
            del detector
            if accepted:
                report(progress, 'loading_extractor', 0, len(accepted))
            extractor = self.get_extractor() if accepted else None
            tasks, predictions = [], []
            by_id = {s['segment_id']: s for s in segments}
            for number, piece in enumerate(accepted):
                report(progress, 'extraction', number, len(accepted))
                key = hashlib.sha256(json.dumps(piece, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]
                item = parser.extraction_input(piece, 'OPPRED_' + key)
                predicted = extractor.predict(item)
                # Mọi span phải chiếu lại đúng block đầu vào; không điền trường thiếu.
                for field, refs in predicted['evidence'].items():
                    quoted = []
                    for ref in refs:
                        source = by_id[ref['segment_id']]
                        if (ref['source_location'] != source['source_location'] or
                                not 0 <= ref['start'] < ref['end'] <= len(source['segment_text'])):
                            raise ValueError('Span trích xuất không khớp block nguồn.')
                        quoted.append(source['segment_text'][ref['start']:ref['end']])
                    if '\n'.join(quoted) != predicted[field]:
                        raise ValueError('Nội dung trường khác nguồn.')
                tasks.append(dict(title=predicted['task_text'][:300], content=predicted['task_text'],
                    source_actor=predicted['source_actor'], deadline_raw=predicted['deadline_raw'],
                    due_date=predicted['deadline_iso'], deliverable=predicted['deliverable'],
                    source_quote=piece['text'], source_location=piece['source_location']))
                predictions.append(dict(predicted, source_text=piece['text']))
            report(progress, 'extraction', len(accepted), len(accepted))
            metadata = dict(self.status(), classifier_manifest=classifier, adapter_sha256=sha256(Path(__file__)),
                detector_thresholds=thresholds,
                extractor=extractor.provenance() if extractor else None,
                predictions=predictions, source_blocks=segments,
                prediction_units=[dict(piece=p, prediction=l) for p, l in zip(pieces, labels)],
                phases=[dict(phase='detection', status='complete', pieces=len(pieces), accepted=len(accepted)),
                        dict(phase='field_extraction', status='complete', tasks=len(tasks))],
                elapsed_seconds=round(time.monotonic() - started, 3), no_end_to_end_accuracy_claim=True)
            return dict(method='phobert_structured_span_v2_trial', tasks=tasks, metadata=metadata)
        except (OSError, ValueError, ImportError, RuntimeError, KeyError) as exc:
            raise AIUnavailable('Pipeline thử nghiệm chưa xử lý được; kiểm tra model/hash/cấu hình. Có thể tạo công việc thủ công.') from exc

    def _route(self, task, departments, as_of):
        return self._route_many([task], departments, as_of)[0]

    def route_many(self, tasks, departments, as_of):
        if not tasks:
            return []
        with self.inference_lock:
            return self._route_many(tasks, departments, as_of)

    def _route_many(self, tasks, departments, as_of):
        try:
            _, _, routing = research_modules()
            catalog_path = local_path(self.root, self.config['unit_catalog'])
            catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
            routing.rules.validate_config(catalog, self.root)
            mapping = self.config['department_codes']
            if len(set(mapping.values())) != len(mapping):
                raise ValueError('Mã phòng nghiệp vụ không được ánh xạ trùng.')
            by_code = {d['code']: d for d in departments if d['active'] and d['authority'] and d['valid_from']
                and d['valid_from'] <= as_of and (not d['valid_to'] or d['valid_to'] >= as_of)}
            if self.encoder is None:
                self.detector = self.extractor = None
                gc.collect()
                self.encoder = EmbeddingEncoder(local_path(self.root, self.config['embedding_path']))
            catalog_sha = sha256(catalog_path)
            runtime_sha = hashlib.sha256(json.dumps(self.config, sort_keys=True).encode()).hexdigest()
            router = routing.Router(catalog, catalog_sha, self.encoder,
                self.config.get('similarity_threshold', .35), self.config.get('similarity_margin', .05),
                self.config.get('hybrid_alpha', .75))
            return [self._route_result(router, task, as_of, by_code, mapping, catalog_sha, runtime_sha) for task in tasks]
        except (OSError, ValueError, ImportError, RuntimeError, KeyError) as exc:
            raise AIUnavailable('Chưa tạo được gợi ý hybrid; kiểm tra danh mục, căn cứ và model cục bộ.') from exc

    def _route_result(self, router, task, as_of, by_code, mapping, catalog_sha, runtime_sha):
        prediction = router.predict(task['content'], as_of, 'hybrid')
        scores = prediction['details']['scores']
        candidates = [dict(department_id=by_code[mapping[c['unit_id']]]['id'],
            name=by_code[mapping[c['unit_id']]]['name'], score=c['score'], matched_terms=[],
            authority=c['authority_source'], operational_authority=by_code[mapping[c['unit_id']]]['authority'],
            unit_id=c['unit_id']) for c in scores if mapping.get(c['unit_id']) in by_code]
        selected = by_code.get(mapping.get(prediction['pred_unit']))
        missing = [u['unit_id'] for u in router.config['units'] if mapping.get(u['unit_id']) not in by_code]
        abstain = prediction['abstain'] or selected is None or bool(missing)
        return dict(method='task_hybrid_constraints_v1_trial', candidates=candidates, abstain=abstain,
            proposed_department_id='' if abstain else selected['id'],
            reason='missing_operational_department_mapping' if missing else prediction['reason'],
            missing_unit_ids=missing, routing_as_of=as_of, catalog_sha256=catalog_sha,
            runtime_config_sha256=runtime_sha,
            score_type='hybrid_similarity_not_probability', original_prediction=prediction,
            scope='ASSISTED_OPERATION_NOT_GOLD', human_confirmation_required=True)
