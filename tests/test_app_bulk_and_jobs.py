"""Kiểm phân tích nền, xác nhận/hủy hàng loạt, phân tích lại và detector group-CV.

Chỉ dùng văn bản, phòng, nhãn và checkpoint TỔNG HỢP; không mở corpus/gold/model thật.
"""
import base64
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/govdoc/backend'))
sys.path.insert(0, str(ROOT / 'tests'))
import ai_runtime
import research_runtime as research
import test_document_operations as operations
import test_research_app as adapter

LINES = ['Yêu cầu rà soát ngân sách năm 2027 của phường.',
         'Tổ chức kiểm tra vệ sinh môi trường trên địa bàn.',
         'Triển khai nhiệm vụ chưa rõ lĩnh vực phụ trách.']


class Base(unittest.TestCase):
    setUp = operations.OperationsTests.setUp
    tearDown = operations.OperationsTests.tearDown
    post = operations.OperationsTests.post
    document = operations.OperationsTests.document
    account = operations.OperationsTests.account
    department = operations.OperationsTests.department
    task_state = operations.OperationsTests.task_state

    def units(self):
        grounds = dict(authority='Căn cứ GIẢ ĐỊNH kiểm thử', valid_from='2020-01-01')
        return (self.department('NS', functions='ngân sách', **grounds),
                self.department('MT', functions='môi trường', **grounds))

    def wait(self, doc, timeout=60):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            job = self.client.get('/api/documents/' + doc + '/analysis-job').json()
            if job['status'] in {'completed', 'failed'}:
                return job
            time.sleep(.05)
        self.fail('Job phân tích nền không kết thúc.')

    def tasks(self, doc):
        return self.client.get('/api/documents/' + doc).json()['tasks']

    def suggested(self, doc):
        self.post('/documents/' + doc + '/routing-suggestions', {})
        return {t['content']: t for t in self.tasks(doc) if t['status'] == 'draft'}

    def item(self, task):
        s = task['routing_suggestion']
        return dict(task_id=task['id'], version=task['version'], suggestion_id=s['suggestion_id'],
                    department_id=s['proposed_department_id'])


class BackgroundJobTests(Base):
    def test_intake_background_job_creates_tasks_and_reports_completion(self):
        result = self.post('/documents', dict(title='Văn bản TỔNG HỢP nền', filename='synthetic.txt',
            content_base64=base64.b64encode('\n'.join(LINES).encode()).decode(), auto_analyze=True, background=True))
        self.assertNotIn('analysis', result)
        self.assertIn(result['analysis_job']['status'], {'queued', 'running', 'completed'})
        job = self.wait(result['id'])
        self.assertEqual(job['status'], 'completed', job)
        self.assertEqual(job['result']['created_tasks'], 3)
        self.assertEqual(len(self.tasks(result['id'])), 3)
        self.assertEqual(self.client.get('/api/documents/' + result['id']).json()['analysis']['runs'], 1)
        again = self.client.post('/api/documents/' + result['id'] + '/analysis-job', json={})
        self.assertEqual(again.status_code, 409)

    def test_only_one_job_per_document_and_routing_waits_for_jobs(self):
        release, entered = threading.Event(), threading.Event()

        class SlowAI(ai_runtime.LocalAI):
            def analyze(inner, blocks):
                entered.set()
                release.wait(20)
                return super().analyze(blocks)
        self.app.state.ai = SlowAI(config={})
        doc = self.document('\n'.join(LINES))
        self.post('/documents/' + doc + '/analysis-job', {})
        self.assertTrue(entered.wait(10))
        self.assertEqual(self.client.post('/api/documents/' + doc + '/analysis-job', json={}).status_code, 409)
        self.assertEqual(self.client.post('/api/documents/' + doc + '/routing-suggestions', json={}).status_code, 409)
        release.set()
        self.assertEqual(self.wait(doc)['status'], 'completed')

    def test_failed_job_keeps_document_and_allows_retry(self):
        class BrokenAI:
            def analyze(self, blocks):
                raise ai_runtime.AIUnavailable('Model GIẢ ĐỊNH không khả dụng.')
        self.app.state.ai = BrokenAI()
        doc = self.document('\n'.join(LINES))
        self.post('/documents/' + doc + '/analysis-job', {})
        job = self.wait(doc)
        self.assertEqual(job['status'], 'failed')
        self.assertIn('không khả dụng', job['error'])
        self.assertIsNone(self.client.get('/api/documents/' + doc).json()['analysis'])
        self.app.state.ai = ai_runtime.LocalAI(config={})
        self.post('/documents/' + doc + '/analysis-job', {})
        self.assertEqual(self.wait(doc)['status'], 'completed')

    def test_holdout_and_permissions_are_checked_before_queueing(self):
        doc = self.document('\n'.join(LINES))
        with self.app.state.store.connect() as db:
            digest = db.execute('SELECT source_sha256 FROM documents WHERE id=?', (doc,)).fetchone()[0]
        reservation = self.directory / 'reserved.json'
        reservation.write_text(json.dumps(dict(reserved_documents=[dict(document_id='SYN', file_sha256=digest)])))
        self.app.state.holdout_reservation_path = reservation
        self.assertEqual(self.client.post('/api/documents/' + doc + '/analysis-job', json={}).status_code, 409)
        self.assertEqual(self.client.get('/api/documents/' + doc + '/analysis-job').json()['status'], 'none')
        manager, _ = self.account('manager_jobs', 'manager', self.department('X1'))
        self.assertEqual(manager.post('/api/documents/' + doc + '/analysis-job', json={}).status_code, 403)

    def test_research_progress_reaches_detection_and_extraction(self):
        ai = adapter.runtime()
        phases = []
        with patch.object(ai, 'get_extractor', return_value=adapter.Extractor()), \
             patch('ai_runtime.segment_words', side_effect=lambda t: t):
            ai.analyze_document([dict(location='Dòng 1', text=adapter.TEXT)], 'SYN',
                                progress=lambda p, d, t: phases.append((p, d, t)))
        names = [p for p, _, _ in phases]
        self.assertIn('detection', names)
        self.assertIn(('extraction', 1, 1), phases)


class BulkDispatchTests(Base):
    def setUp(self):
        super().setUp()
        self.ns, self.mt = self.units()
        self.doc = self.document('\n'.join(LINES))
        self.post('/documents/' + self.doc + '/analyze', {})
        self.drafts = self.suggested(self.doc)

    def test_confirms_only_reviewed_unique_suggestions_in_one_step(self):
        a, b = self.drafts[LINES[0]], self.drafts[LINES[1]]
        self.assertTrue(self.drafts[LINES[2]]['routing_suggestion']['abstain'])
        result = self.post('/documents/' + self.doc + '/dispatch-suggested',
                           dict(items=[self.item(a), self.item(b)], note='Cán bộ đã xem và xác nhận GIẢ ĐỊNH.'))
        self.assertEqual(result['dispatched'], 2)
        self.assertEqual(self.task_state(a['id'])['department_id'], self.ns)
        self.assertEqual(self.task_state(b['id'])['department_id'], self.mt)
        self.assertEqual(self.task_state(a['id'])['status'], 'dispatched')
        self.assertEqual(self.task_state(self.drafts[LINES[2]]['id'])['status'], 'draft')
        with self.app.state.store.connect() as db:
            details = [json.loads(r[0]) for r in db.execute("SELECT detail_json FROM events WHERE action='task_dispatched'")]
        self.assertEqual({d['decision_type'] for d in details}, {'human_bulk_confirmation_of_suggestion'})
        self.assertEqual({d['batch_id'] for d in details}, {result['batch_id']})

    def test_any_invalid_row_rolls_back_whole_batch(self):
        a, b, c = (self.drafts[x] for x in LINES)
        note = 'Xác nhận GIẢ ĐỊNH.'
        endpoint = '/api/documents/' + self.doc + '/dispatch-suggested'
        wrong = dict(self.item(b), department_id=self.ns)
        self.assertEqual(self.client.post(endpoint, json=dict(items=[self.item(a), wrong], note=note)).status_code, 400)
        abstain = dict(task_id=c['id'], version=c['version'], suggestion_id=c['routing_suggestion']['suggestion_id'],
                       department_id=self.ns)
        self.assertEqual(self.client.post(endpoint, json=dict(items=[self.item(a), abstain], note=note)).status_code, 400)
        stale = self.item(b)
        self.post('/tasks/' + b['id'] + '/routing-suggestions', {})
        self.assertEqual(self.client.post(endpoint, json=dict(items=[self.item(a), stale], note=note)).status_code, 409)
        self.assertEqual(self.client.post(endpoint, json=dict(items=[self.item(a), self.item(a)], note=note)).status_code, 400)
        self.assertEqual(self.client.post(endpoint, json=dict(items=[self.item(a)], note='')).status_code, 422)
        self.assertTrue(all(self.task_state(t['id'])['status'] == 'draft' for t in (a, b, c)))

    def test_other_document_and_department_roles_are_rejected(self):
        a = self.drafts[LINES[0]]
        other = self.document('Văn bản TỔNG HỢP khác để kiểm thử phạm vi.')
        body = dict(items=[self.item(a)], note='Xác nhận GIẢ ĐỊNH.')
        self.assertEqual(self.client.post('/api/documents/' + other + '/dispatch-suggested', json=body).status_code, 404)
        manager, _ = self.account('manager_bulk', 'manager', self.ns)
        self.assertEqual(manager.post('/api/documents/' + self.doc + '/dispatch-suggested', json=body).status_code, 403)
        self.assertEqual(self.task_state(a['id'])['status'], 'draft')

    def test_bulk_cancel_drafts_keeps_history_and_is_atomic(self):
        a, b, c = (self.drafts[x] for x in LINES)
        self.post('/tasks/' + a['id'] + '/dispatch', dict(version=a['version'], department_id=self.ns, note='Giao GIẢ ĐỊNH.'))
        endpoint = '/api/documents/' + self.doc + '/tasks/cancel'
        mixed = [dict(task_id=b['id'], version=b['version']), dict(task_id=a['id'], version=self.task_state(a['id'])['version'])]
        self.assertEqual(self.client.post(endpoint, json=dict(items=mixed, note='Hủy GIẢ ĐỊNH.')).status_code, 400)
        self.assertEqual(self.task_state(b['id'])['status'], 'draft')
        result = self.post('/documents/' + self.doc + '/tasks/cancel',
                           dict(items=[dict(task_id=t['id'], version=t['version']) for t in (b, c)], note='Việc thừa GIẢ ĐỊNH.'))
        self.assertEqual(result['cancelled'], 2)
        self.assertEqual({self.task_state(t['id'])['status'] for t in (b, c)}, {'cancelled'})
        history = self.client.get('/api/documents/' + self.doc + '/history').json()
        self.assertEqual(sum(e['action'] == 'task_cancel' for e in history), 2)

    def test_bulk_routing_only_fills_missing_or_stale_suggestions(self):
        self.assertEqual(self.post('/documents/' + self.doc + '/routing-suggestions', {})['suggested'], 0)
        a = self.drafts[LINES[0]]
        self.client.put('/api/tasks/' + a['id'], json=dict(version=a['version'], title='Sửa GIẢ ĐỊNH',
                        content='Rà soát ngân sách đã chỉnh sửa.'))
        result = self.post('/documents/' + self.doc + '/routing-suggestions', {})
        self.assertEqual((result['suggested'], result['routed']), (1, 1))
        self.assertEqual(self.post('/documents/' + self.doc + '/routing-suggestions', dict(only_missing=False))['suggested'], 3)


class TextOnlyExtractor(adapter.Extractor):
    """Chỉ trích nội dung bằng đúng span nguồn; các trường khác để trống."""

    def predict(self, item):
        return dict(task_id=item['task_id'], document_id=item['document_id'], task_text=item['source_text'],
            source_actor='', deadline_raw='', deadline_iso='', deadline_type='', deliverable='', actor_role='',
            evidence=dict(task_text=item['source_refs']))


class ReanalysisTests(Base):
    def test_reanalysis_replaces_only_untouched_machine_drafts(self):
        ns, _ = self.units()
        ai = adapter.runtime()
        self.app.state.ai = ai
        doc = self.document('\n'.join(LINES))
        with patch.object(ai, 'get_extractor', return_value=TextOnlyExtractor()), \
             patch('ai_runtime.segment_words', side_effect=lambda t: t), \
             patch.object(ai, 'route_many', return_value=None) as router:
            router.side_effect = lambda tasks, deps, as_of: [dict(abstain=True, method='SYN', candidates=[],
                proposed_department_id='') for _ in tasks]
            self.post('/documents/' + doc + '/analyze', {})
            first = {t['content']: t for t in self.tasks(doc)}
            untouched, edited, sent = (first[x] for x in LINES)
            original = self.client.get('/api/tasks/' + untouched['id'] + '/machine-proposal').json()
            self.client.put('/api/tasks/' + edited['id'], json=dict(version=1, title='Sửa GIẢ ĐỊNH', content=LINES[1],
                source_quote=edited['source_quote'], source_location=edited['source_location']))
            self.post('/tasks/' + sent['id'] + '/dispatch', dict(version=1, department_id=ns, note='Giao GIẢ ĐỊNH.'))
            endpoint = '/api/documents/' + doc + '/analysis-job'
            self.assertEqual(self.client.post(endpoint, json=dict(reanalyze=True)).status_code, 400)
            self.post('/documents/' + doc + '/analysis-job', dict(reanalyze=True, note='Đổi detector GIẢ ĐỊNH.'))
            job = self.wait(doc)
        self.assertEqual(job['status'], 'completed', job)
        self.assertEqual((job['result']['replaced_tasks'], job['result']['skipped_existing'], job['result']['created_tasks']), (1, 2, 1))
        states = {t['id']: t['status'] for t in self.tasks(doc)}
        self.assertEqual(states[untouched['id']], 'cancelled')
        self.assertEqual(states[edited['id']], 'draft')
        self.assertEqual(states[sent['id']], 'dispatched')
        before = {t['id'] for t in first.values()}
        fresh = [t for t in self.tasks(doc) if t['id'] not in before]
        self.assertEqual([t['content'] for t in fresh], [LINES[0]])
        self.assertEqual(self.client.get('/api/tasks/' + untouched['id'] + '/machine-proposal').json(), original)
        self.assertEqual(self.client.get('/api/tasks/' + fresh[0]['id'] + '/machine-proposal').json()['task']['content'], LINES[0])
        view = self.client.get('/api/documents/' + doc).json()
        self.assertEqual(view['analysis']['runs'], 2)
        with self.app.state.store.connect() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM analyses').fetchone()[0], 1)

    def test_reanalysis_respects_human_cancellation_but_not_superseded_drafts(self):
        ai = adapter.runtime()
        self.app.state.ai = ai
        doc = self.document('\n'.join(LINES))
        with patch.object(ai, 'get_extractor', return_value=TextOnlyExtractor()), \
             patch('ai_runtime.segment_words', side_effect=lambda t: t):
            self.post('/documents/' + doc + '/analyze', {})
            first = {t['content']: t for t in self.tasks(doc)}
            spurious = first[LINES[0]]
            self.post('/documents/' + doc + '/tasks/cancel', dict(items=[dict(task_id=spurious['id'], version=1)],
                      note='Người dùng hủy việc thừa GIẢ ĐỊNH.'))
            results = []
            for run in range(2):
                self.post('/documents/' + doc + '/analysis-job', dict(reanalyze=True, note='Lần ' + str(run)))
                results.append(self.wait(doc)['result'])
        # Lần 1: thay 2 việc chưa ai đụng, bỏ qua nguồn người đã hủy. Lần 2: việc lần 1 bị thay
        # không chặn việc tạo lại cùng nguồn.
        self.assertEqual([(r['replaced_tasks'], r['skipped_existing'], r['created_tasks']) for r in results],
                         [(2, 1, 2), (2, 1, 2)])
        active = [t['content'] for t in self.tasks(doc) if t['status'] == 'draft']
        self.assertEqual(sorted(active), sorted(LINES[1:]))

    def test_reanalysis_requires_previous_analysis(self):
        doc = self.document('\n'.join(LINES))
        response = self.client.post('/api/documents/' + doc + '/analysis-job', json=dict(reanalyze=True, note='Lý do GIẢ ĐỊNH.'))
        self.assertEqual(response.status_code, 400)


class GroupCVManifestTests(unittest.TestCase):
    def checkpoint(self, root, **changes):
        path = root / 'run/checkpoint'
        path.mkdir(parents=True, exist_ok=True)
        manifest = dict(scope=research.GROUPCV_SCOPE, base_revision=ai_runtime.PHOBERT_REVISION,
            test_used=False, holdout_used=False, max_length=128,
            thresholds=dict(task=.5, commune_conditional=.35),
            threshold_amendment=dict(field='task', from_value=.1, to_value=.5,
                                     decided_before_holdout_second_evaluation=True))
        manifest.update(changes)
        (path / 'ai_manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        (path.parent / 'completion.json').write_text(json.dumps(dict(status='complete', checkpoint='run\\checkpoint')))
        return path, manifest

    def test_valid_manifest_and_rejections(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, manifest = self.checkpoint(root)
            digest = ai_runtime.sha256(path / 'ai_manifest.json')
            self.assertEqual(research.validate_groupcv_manifest(manifest, path, digest),
                             dict(task=.5, commune_conditional=.35))
            with self.assertRaisesRegex(ValueError, 'hash'):
                research.validate_groupcv_manifest(manifest, path, '0' * 64)
            bad = [dict(scope='TARGET_UNIT_DETECTION_DEV_NOT_E3_E4_E5'), dict(holdout_used=True),
                   dict(test_used=None), dict(base_revision='other'),
                   dict(thresholds=dict(task=.5, commune=.35)), dict(thresholds=dict(task=1.2, commune_conditional=.35)),
                   dict(threshold_amendment=dict(field='task', to_value=.1, decided_before_holdout_second_evaluation=True))]
            for change in bad:
                with self.subTest(change=change), self.assertRaises(ValueError):
                    research.validate_groupcv_manifest(dict(manifest, **change), path)
            (path.parent / 'completion.json').write_text(json.dumps(dict(status='running', checkpoint='run/checkpoint')))
            with self.assertRaisesRegex(ValueError, 'hoàn tất'):
                research.validate_groupcv_manifest(manifest, path)

    def test_decoding_uses_manifest_thresholds_with_greater_equal(self):
        thresholds = dict(task=.5, commune_conditional=.35)
        result = research.decode_with_thresholds([.5, .3, .2], thresholds)
        self.assertEqual((result['pred_task_present'], result['pred_commune_relevance']), ('1', '1'))
        self.assertEqual(ai_runtime.decode_probabilities([.5, .3, .2])['pred_commune_relevance'], '0')
        below = research.decode_with_thresholds([.51, .3, .19], thresholds)
        self.assertEqual((below['pred_task_present'], below['pred_commune_relevance']), ('0', '0'))

    def test_runtime_selects_groupcv_loader_by_scope_without_loading_real_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.checkpoint(root)
            ai = research.ResearchAI(root, config=dict(detection='phobert', checkpoint='run/checkpoint'))
            self.assertEqual(ai.status()['detector_scope'], research.GROUPCV_SCOPE)
            with patch.object(research, 'GroupCVDetector', side_effect=ValueError('SYNTHETIC')) as loader:
                with self.assertRaises(ai_runtime.AIUnavailable):
                    ai.get_detector()
            loader.assert_called_once()


if __name__ == '__main__':
    unittest.main()
