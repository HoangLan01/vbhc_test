"""Kiểm adapter bằng nguồn/nhãn tổng hợp; không mở corpus hoặc gold thật."""
import base64
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/govdoc/backend'))
import ai_runtime
import research_runtime as research
import test_document_operations as operations

TEXT = 'UBND phường rà soát ngân sách, gửi báo cáo trước ngày 20/12/2026.'


class Detector:
    manifest = dict(scope='SYNTHETIC_TEST', max_length=128)

    def tokenizer(self, text):
        return dict(input_ids=text.split())

    def predict(self, texts):
        return [ai_runtime.decode_probabilities([.1, .1, .8]) for _ in texts]


class Extractor:
    def provenance(self):
        return dict(architecture='SYNTHETIC_TEST', model_sha256='SYNTHETIC_TEST')

    def predict(self, item):
        ref = dict(item['source_refs'][0])
        ref['end'] = ref['start'] + len('UBND phường')
        return dict(task_id=item['task_id'], document_id=item['document_id'], task_text=item['source_text'],
            source_actor='UBND phường', deadline_raw='', deadline_iso='', deadline_type='',
            deliverable='', actor_role='', evidence=dict(task_text=item['source_refs'], source_actor=[ref]))


def runtime(root=ROOT):
    result = research.ResearchAI(root, config=dict(detection='phobert', extractor='fixture',
        routing='hybrid', unit_catalog='units.json', department_codes={'U1': 'U1'},
        embedding_path='fixture', similarity_threshold=.1))
    result.detector = Detector()
    return result


class AdapterTests(unittest.TestCase):
    def test_source_offsets_and_unknown_fields_are_preserved(self):
        ai = runtime()
        with patch.object(ai, 'get_extractor', return_value=Extractor()), patch('ai_runtime.segment_words', side_effect=lambda t: t):
            result = ai.analyze([dict(location='page:1/block:1', text='  ' + TEXT)])
        self.assertEqual(result['tasks'][0]['source_quote'], TEXT)
        self.assertEqual(result['tasks'][0]['source_actor'], 'UBND phường')
        self.assertEqual(result['tasks'][0]['deadline_raw'], '')
        self.assertEqual(result['metadata']['predictions'][0]['evidence']['source_actor'][0]['start'], 2)
        self.assertEqual(result['metadata']['phases'][1]['status'], 'complete')
        self.assertTrue(ai.status()['local_only'])

    def test_invalid_span_fails_without_rules_or_partial_result(self):
        class BadExtractor(Extractor):
            def predict(self, item):
                result = super().predict(item)
                result['source_actor'] = 'Chủ thể không có trong nguồn'
                return result
        ai = runtime()
        with patch.object(ai, 'get_extractor', return_value=BadExtractor()), patch('ai_runtime.segment_words', side_effect=lambda t: t):
            with self.assertRaises(ai_runtime.AIUnavailable):
                ai.analyze([dict(location='Dòng 1', text=TEXT)])

    def test_negative_document_does_not_load_extractor(self):
        ai = runtime()
        with patch.object(ai.detector, 'predict', return_value=[ai_runtime.decode_probabilities([.9, .05, .05])]), \
             patch.object(ai, 'get_extractor') as loader, patch('ai_runtime.segment_words', side_effect=lambda t: t):
            self.assertEqual(ai.analyze([dict(location='Dòng 1', text=TEXT)])['tasks'], [])
            loader.assert_not_called()

    def test_model_checksum_is_checked_before_loading(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            checkpoint = root / 'run/checkpoint'
            checkpoint.mkdir(parents=True)
            (checkpoint / 'model.pt').write_bytes(b'SYNTHETIC_WRONG_WEIGHT')
            (checkpoint / 'target_extractor_manifest.json').write_text(json.dumps(dict(architecture='structured_span_v2')))
            (checkpoint.parent / 'completion.json').write_text(json.dumps(dict(status='complete', outputs={})))
            with self.assertRaisesRegex(ValueError, 'hash'):
                research.StructuredExtractor(root, 'run/checkpoint')

    def test_pdf_block_reader_keeps_separate_source_locations(self):
        import pymupdf
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'synthetic.pdf'
            with pymupdf.open() as pdf:
                page = pdf.new_page()
                page.insert_text((50, 50), 'SYNTHETIC FIRST BLOCK')
                page.insert_text((50, 150), 'SYNTHETIC SECOND BLOCK')
                pdf.save(path)
            blocks = runtime().read_document(path)
            self.assertEqual([b['location'] for b in blocks], ['page:1/block:1', 'page:1/block:2'])

    def test_hybrid_uses_catalog_and_requires_explicit_active_department_mapping(self):
        class Encoder:
            def encode(self, texts):
                return [[1., 0.] for _ in texts]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'authority.txt').write_text('Căn cứ GIẢ ĐỊNH kiểm thử.', encoding='utf-8')
            catalog = dict(confirmed=True, catalog_complete=True, confirmed_by='SYNTHETIC_TEST', units=[dict(
                unit_id='U1', unit_name='Đơn vị GIẢ ĐỊNH', keywords=['ngân sách'], authority_source='Căn cứ GIẢ ĐỊNH',
                source_file='authority.txt', source_sha256=ai_runtime.sha256(root / 'authority.txt'),
                valid_from='2020-01-01', valid_to='')])
            (root / 'units.json').write_text(json.dumps(catalog), encoding='utf-8')
            ai = runtime(root)
            ai.encoder = Encoder()
            departments = [dict(id='OP1', code='U1', name='Phòng nghiệp vụ GIẢ ĐỊNH', functions='ngân sách',
                active=1, authority='Căn cứ GIẢ ĐỊNH trong app', valid_from='2020-01-01', valid_to='')]
            result = ai.route(dict(content='Rà soát ngân sách'), departments, '2026-12-17')
            self.assertFalse(result['abstain'])
            self.assertEqual(result['proposed_department_id'], 'OP1')
            self.assertEqual(result['candidates'][0]['unit_id'], 'U1')
            departments[0]['code'] = 'WRONG'
            result = ai.route(dict(content='Rà soát ngân sách'), departments, '2026-12-17')
            self.assertTrue(result['abstain'])
            self.assertEqual(result['proposed_department_id'], '')
            self.assertEqual(result['missing_unit_ids'], ['U1'])
            departments[0].update(code='U1', active=0)
            self.assertTrue(ai.route(dict(content='ngân sách'), departments, '2026-12-17')['abstain'])


class AppIntegrationTests(unittest.TestCase):
    # Tái dùng helper HTTP, không chạy lại các test của lớp nghiệp vụ.
    setUp = operations.OperationsTests.setUp
    tearDown = operations.OperationsTests.tearDown
    post = operations.OperationsTests.post
    document = operations.OperationsTests.document
    account = operations.OperationsTests.account
    department = operations.OperationsTests.department
    task_state = operations.OperationsTests.task_state

    def test_proposal_is_immutable_linked_to_task_and_permission_filtered(self):
        ai = runtime()
        self.app.state.ai = ai
        doc = self.document(TEXT)
        with patch.object(ai, 'get_extractor', return_value=Extractor()), patch('ai_runtime.segment_words', side_effect=lambda t: t):
            result = self.post('/documents/' + doc + '/analyze', {})
        self.assertEqual(result['method'], 'phobert_structured_span_v2_trial')
        view = self.client.get('/api/documents/' + doc).json()
        task = view['tasks'][0]
        endpoint = '/api/tasks/' + task['id'] + '/machine-proposal'
        original = self.client.get(endpoint).json()
        self.assertEqual(original['prediction']['source_actor'], 'UBND phường')
        self.assertEqual(original['prediction']['document_id'], doc)
        self.assertEqual(original['document_source_sha256'], view['source_sha256'])
        self.assertEqual(original['task']['content'], TEXT)
        changed = copy.deepcopy(original['task'])
        changed.update(version=task['version'], content='Nội dung đã sửa GIẢ ĐỊNH')
        self.assertEqual(self.client.put('/api/tasks/' + task['id'], json=changed).status_code, 200)
        self.assertEqual(self.client.get(endpoint).json(), original)
        staff, _ = self.account('other_staff', 'staff', self.department())
        self.assertEqual(staff.get(endpoint).status_code, 404)
        self.assertEqual(self.client.post('/api/documents/' + doc + '/analyze', json={}).status_code, 409)
        self.assertEqual(len(self.client.get('/api/documents/' + doc).json()['tasks']), 1)

    def test_failed_extraction_keeps_manual_operations_available(self):
        ai = runtime()
        self.app.state.ai = ai
        doc = self.document(TEXT)
        with patch.object(ai, 'get_extractor', side_effect=OSError('SYNTHETIC_ERROR')), patch('ai_runtime.segment_words', side_effect=lambda t: t):
            self.assertEqual(self.client.post('/api/documents/' + doc + '/analyze', json={}).status_code, 503)
        self.assertEqual(self.client.get('/api/documents/' + doc).json()['tasks'], [])
        self.assertTrue(self.post('/documents/' + doc + '/tasks', dict(title='Thủ công', content='Nội dung tổng hợp.'))['id'])

    def test_intake_keeps_source_when_automatic_analysis_fails(self):
        ai = runtime()
        self.app.state.ai = ai
        with patch.object(ai, 'analyze_document', side_effect=ai_runtime.AIUnavailable('Lỗi mô hình tổng hợp.')):
            result = self.post('/documents', dict(title='Mẫu kiểm thử', filename='synthetic.txt',
                content_base64=base64.b64encode(TEXT.encode()).decode(), auto_analyze=True))
        self.assertEqual(result['analysis_error'], 'Lỗi mô hình tổng hợp.')
        doc = self.client.get('/api/documents/' + result['id']).json()
        self.assertEqual(doc['blocks'][0]['text'], TEXT)
        self.assertIsNone(doc['analysis'])
        self.assertEqual(doc['tasks'], [])


if __name__ == '__main__':
    unittest.main()
