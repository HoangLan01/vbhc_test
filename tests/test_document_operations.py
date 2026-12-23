"""Kiểm thử nghiệp vụ độc lập bằng tài liệu, phòng và nhân sự tổng hợp."""
import base64
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'apps/govdoc/backend'))
import govdoc_api as ops


class OperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.app = ops.create_app(self.directory)
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        result = self.client.post('/api/setup', json={'username': 'admin', 'password': 'test-password-1234'})
        self.assertEqual(result.status_code, 200, result.text)
        self.client.headers['x-csrf-token'] = result.json()['csrf']
        self.user = result.json()['user']

    def tearDown(self):
        self.temp.cleanup()

    def post(self, path, body, client=None):
        result = (client or self.client).post('/api'+path, json=body)
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def department(self, code='U1', **extra):
        return self.post('/departments', dict(code=code, name='Đơn vị tổng hợp '+code, **extra))['id']

    def account(self, name, role, dep=''):
        self.post('/users', dict(username=name, display_name=name, role=role, department_id=dep, password='test-password-1234'))
        client = TestClient(self.app)
        self.addCleanup(client.close)
        result = self.post('/login', dict(username=name, password='test-password-1234'), client)
        client.headers['x-csrf-token'] = result['csrf']
        return client, result['user']['id']

    def document(self, text='Rà soát hồ sơ và hoàn thành trước ngày 20/12/2026.'):
        return self.post('/documents', dict(title='Văn bản TỔNG HỢP kiểm thử', number='TEST/01', issuer='Cơ quan giả định',
            issued_date='2026-12-04', filename='synthetic.txt', content_base64=base64.b64encode(text.encode()).decode()))['id']

    def task(self, doc, title='Công việc tổng hợp', **extra):
        return self.post('/documents/'+doc+'/tasks', dict(title=title, content='Nội dung tổng hợp dùng kiểm thử.', **extra))['id']

    def task_state(self, tid):
        return next(t for t in self.client.get('/api/tasks').json() if t['id'] == tid)

    def dispatch(self, tid, department):
        self.post('/tasks/'+tid+'/dispatch', dict(version=self.task_state(tid)['version'], department_id=department, note='Giao theo quyết định người dùng.'))

    def assign(self, tid, uid, client=None):
        self.post('/tasks/'+tid+'/assign', dict(version=self.task_state(tid)['version'], user_id=uid, note='Giao chuyên viên tổng hợp.'), client)

    def transition(self, tid, action, client=None):
        self.post('/tasks/'+tid+'/transition', dict(version=self.task_state(tid)['version'], action=action, note='Kết quả tổng hợp kiểm thử.'), client)

    def test_startup_without_research_files_auth_csrf_and_no_seed_data(self):
        self.assertEqual(self.client.get('/api/documents').json(), [])
        self.assertEqual(self.client.get('/api/departments').json(), [])
        self.assertEqual(self.client.get('/api/dashboard').json()['documents'], 0)
        self.assertEqual(self.client.get('/api/health').json()['service'], 'document_operations')
        self.assertFalse((self.directory/'data').exists())
        self.assertEqual(self.client.post('/api/logout', headers={'x-csrf-token': ''}).status_code, 403)
        self.assertEqual(self.client.get('/api/me', headers={'origin':'https://evil.test'}).status_code, 403)
        self.assertEqual(self.client.get('/api/me', headers={'host':'evil.test'}).status_code, 403)
        with self.app.state.store.connect() as db:
            row = db.execute('SELECT * FROM users').fetchone()
            self.assertNotIn('test-password-1234', row['password_hash'])
        self.assertEqual(self.client.post('/api/logout').status_code, 200)
        self.assertEqual(self.client.get('/api/documents').status_code, 401)

    def test_task_department_and_staff_permissions_keep_whole_document_visible(self):
        u1, u2 = self.department(), self.department('U2')
        m1, _ = self.account('manager1','manager',u1)
        m2, _ = self.account('manager2','manager',u2)
        staff, uid = self.account('staff1','staff',u1)
        peer, _ = self.account('peer1','staff',u1)
        doc = self.document('Nội dung tổng hợp số một.\nNội dung tổng hợp số hai.')
        first, second = self.task(doc), self.task(doc, 'Công việc của phòng khác')
        self.dispatch(first,u1)
        self.dispatch(second,u2)
        self.assertEqual([t['id'] for t in m1.get('/api/documents/'+doc).json()['tasks']], [first])
        self.assertEqual([t['id'] for t in m2.get('/api/documents/'+doc).json()['tasks']], [second])
        self.assertEqual(staff.get('/api/documents/'+doc).status_code, 404)
        self.assign(first, uid, m1)
        view = staff.get('/api/documents/'+doc).json()
        self.assertEqual([t['id'] for t in view['tasks']], [first])
        self.assertEqual(len(view['blocks']), 2)
        self.assertEqual(staff.get('/api/documents/'+doc+'/source').status_code, 200)
        self.assertEqual(peer.get('/api/documents/'+doc+'/source').status_code, 404)
        history = staff.get('/api/documents/'+doc+'/history').json()
        self.assertTrue(history)
        self.assertTrue(all(e['task_id']==first for e in history))
        self.assertEqual(staff.get('/api/dashboard').json()['tasks'], 1)
        self.assertEqual(m2.post('/api/tasks/'+first+'/assign', json=dict(version=2,user_id=uid,note='Sai quyền')).status_code, 404)
        self.assertEqual(staff.post('/api/documents',json=dict(title='Không được phép',filename='a.txt',content_base64='YQ==')).status_code, 403)

    def test_workflow_submission_return_completion_and_stale_write(self):
        unit = self.department()
        manager, _ = self.account('manager','manager',unit)
        staff, uid = self.account('staff','staff',unit)
        doc = self.document()
        tid = self.task(doc)
        self.dispatch(tid,unit)
        self.assign(tid,uid,manager)
        stale = self.task_state(tid)['version']
        self.transition(tid,'start',staff)
        self.assertEqual(staff.post('/api/tasks/'+tid+'/transition',json=dict(version=stale,action='submit',note='Phiên cũ')).status_code,409)
        self.transition(tid,'submit',staff)
        self.assertEqual(staff.post('/api/tasks/'+tid+'/transition',json=dict(version=self.task_state(tid)['version'],action='approve',note='Tự duyệt')).status_code,403)
        self.transition(tid,'return',manager)
        self.transition(tid,'start',staff)
        self.transition(tid,'submit',staff)
        self.transition(tid,'approve',manager)
        self.assertEqual(self.task_state(tid)['status'],'completed')
        self.assertEqual(staff.get('/api/dashboard').json()['completed'],1)

    def test_department_clerk_receives_only_own_department_before_assignment(self):
        department, other_department = self.department(), self.department('OTHER')
        invalid = self.client.post('/api/users', json=dict(username='missing_department', display_name='Kiểm thử',
            password='test-password-1234', role='department_clerk'))
        self.assertEqual(invalid.status_code, 400)
        receiver, _ = self.account('department_clerk', 'department_clerk', department)
        outsider, _ = self.account('outside_clerk', 'department_clerk', other_department)
        manager, _ = self.account('manager', 'manager', department)
        staff, staff_id = self.account('worker', 'staff', department)
        doc = self.document()
        task_id = self.task(doc)
        self.dispatch(task_id, department)
        task = self.task_state(task_id)
        self.assertEqual(task['status'], 'awaiting_receipt')
        self.assertEqual(receiver.get('/api/dashboard').json()['awaiting_receipt'], 1)
        self.assertEqual(receiver.get(f'/api/documents/{doc}/source').status_code, 200)
        self.assertEqual(outsider.get(f'/api/documents/{doc}/source').status_code, 404)
        endpoint = '/api/tasks/' + task_id
        receipt = dict(version=task['version'], action='receive', note='Đã nhận tài liệu tổng hợp.')
        assignment = dict(version=task['version'], user_id=staff_id, note='Giao chuyên viên.')
        self.assertEqual(outsider.post(endpoint + '/transition', json=receipt).status_code, 404)
        self.assertEqual(manager.post(endpoint + '/transition', json=receipt).status_code, 403)
        self.assertEqual(manager.post(endpoint + '/assign', json=assignment).status_code, 409)
        self.assertEqual(receiver.post(endpoint + '/assign', json=assignment).status_code, 403)
        self.assertEqual(receiver.get('/api/ai/status').status_code, 200)
        self.assertEqual(receiver.post(f'/api/documents/{doc}/analyze', json={}).status_code, 403)
        self.post('/tasks/' + task_id + '/transition', receipt, receiver)
        self.assertEqual(receiver.post(endpoint + '/transition', json=receipt).status_code, 409)
        self.assertEqual(self.task_state(task_id)['status'], 'dispatched')
        self.assertEqual(receiver.get('/api/dashboard').json()['awaiting_receipt'], 0)
        self.assertEqual(self.task_state(task_id)['assignee_id'], None)
        self.assign(task_id, staff_id, manager)
        self.assertEqual(staff.get('/api/tasks').json()[0]['status'], 'assigned')
        history = receiver.get(f'/api/documents/{doc}/history').json()
        events = [e for e in history if e['action'] == 'task_receive']
        self.assertEqual([e['actor_name'] for e in events], ['department_clerk'])

    def test_recall_revokes_source_access_then_allows_edit_and_new_dispatch(self):
        unit = self.department()
        staff, uid = self.account('staff','staff',unit)
        doc = self.document()
        tid = self.task(doc)
        self.dispatch(tid,unit)
        self.assign(tid,uid)
        payload=dict(version=self.task_state(tid)['version'],title='Tên mới',content='Nội dung tổng hợp mới.')
        self.assertEqual(self.client.put('/api/tasks/'+tid,json=payload).status_code,400)
        self.transition(tid,'recall')
        self.assertEqual(staff.get('/api/documents/'+doc+'/source').status_code,404)
        payload['version']=self.task_state(tid)['version']
        self.assertEqual(self.client.put('/api/tasks/'+tid,json=payload).status_code,200)
        self.dispatch(tid,unit)
        self.assign(tid,uid)
        self.assertEqual(staff.get('/api/documents/'+doc).status_code,200)
        self.transition(tid,'cancel')
        self.assertEqual(staff.get('/api/documents/'+doc).status_code,404)
        self.assertTrue(self.client.get('/api/documents/'+doc+'/history').json())

    def test_analysis_keeps_original_prediction_and_rejects_duplicate_generation(self):
        doc=self.document('Yêu cầu rà soát hồ sơ trước ngày 20/12/2026.\nCăn cứ kế hoạch triển khai nhiệm vụ tổng hợp.')
        result=self.post('/documents/'+doc+'/analyze',{})
        self.assertEqual(result['created_tasks'],1)
        task=self.client.get('/api/documents/'+doc).json()['tasks'][0]
        self.assertEqual(task['status'],'draft')
        self.assertEqual(task['due_date'],'2026-12-20')
        self.assertIsNone(task['department_id'])
        self.assertEqual(self.client.post('/api/documents/'+doc+'/analyze',json={}).status_code,409)
        with self.app.state.store.connect() as db:
            original=db.execute('SELECT output_json FROM analyses').fetchone()[0]
        self.assertIn('Yêu cầu rà soát',original)
        payload=dict(version=1,title='Người dùng điều chỉnh',content='Thực hiện công việc đã được điều chỉnh.')
        self.assertEqual(self.client.put('/api/tasks/'+task['id'],json=payload).status_code,200)
        with self.app.state.store.connect() as db:
            self.assertEqual(db.execute('SELECT output_json FROM analyses').fetchone()[0],original)

    def test_unreadable_upload_can_still_be_processed_manually_and_hash_is_checked(self):
        result=self.post('/documents',dict(title='PDF tổng hợp lỗi để kiểm thử',filename='broken.pdf',content_base64='aW52YWxpZA=='))
        doc=result['id']
        self.assertTrue(result['parse_error'])
        self.assertEqual(self.client.post('/api/documents/'+doc+'/analyze',json={}).status_code,400)
        tid=self.task(doc)
        self.assertTrue(tid)
        self.assertEqual(self.client.get('/api/documents/'+doc+'/source').status_code,200)
        with self.app.state.store.connect() as db:
            path=db.execute('SELECT source_path FROM documents WHERE id=?',(doc,)).fetchone()[0]
        (self.directory/'documents'/path).write_bytes(b'changed')
        self.assertEqual(self.client.get('/api/documents/'+doc+'/source').status_code,409)

    def test_departments_authority_dates_and_cross_department_assignment(self):
        expired=self.department('OLD',valid_from='2020-01-01',valid_to='2020-12-31')
        valid=self.department('ACTIVE')
        other=self.department('OTHER')
        staff,uid=self.account('staff','staff',other)
        tid=self.task(self.document())
        self.assertEqual(self.client.post('/api/tasks/'+tid+'/dispatch',json=dict(version=1,department_id=expired,note='Đơn vị hết hạn')).status_code,400)
        self.dispatch(tid,valid)
        self.assertEqual(self.client.post('/api/tasks/'+tid+'/assign',json=dict(version=2,user_id=uid,note='Sai phòng')).status_code,400)
        self.assertEqual(self.client.post('/api/users',json=dict(username='invalid',display_name='Tài khoản kiểm thử',password='test-password-1234',role='staff')).status_code,400)

    def test_persistence_and_append_only_events(self):
        doc=self.document()
        tid=self.task(doc)
        new_app=ops.create_app(self.directory)
        other=TestClient(new_app)
        self.addCleanup(other.close)
        login=self.post('/login',dict(username='admin',password='test-password-1234'),other)
        other.headers['x-csrf-token']=login['csrf']
        self.assertEqual(other.get('/api/documents/'+doc).json()['tasks'][0]['id'],tid)
        with new_app.state.store.connect(write=True) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute('DELETE FROM events')

    def test_ai_suggestion_history_and_stale_source_reference(self):
        unit=self.department()
        doc=self.document()
        tid=self.task(doc)
        response=self.post('/tasks/'+tid+'/routing-suggestions',{})
        sid=response['suggestion_id']
        self.assertTrue(sid)
        self.assertEqual(self.client.get('/api/ai/status').json()['detection'],'rules')
        changed=self.client.put('/api/tasks/'+tid,json=dict(version=1,title='Nội dung đổi',content='Tổng hợp giả định đã sửa.'))
        self.assertEqual(changed.status_code,200)
        result=self.client.post('/api/tasks/'+tid+'/dispatch',json=dict(version=2,department_id=unit,note='Gợi ý cũ.',suggestion_id=sid))
        self.assertEqual(result.status_code,409)
        fresh=self.post('/tasks/'+tid+'/routing-suggestions',{})
        self.post('/tasks/'+tid+'/dispatch',dict(version=2,department_id=unit,note='Giao theo quyết định.',suggestion_id=fresh['suggestion_id']))
        history=self.client.get('/api/documents/'+doc+'/history').json()
        self.assertTrue(any(e['action']=='routing_suggested' for e in history))

    def test_model_failure_is_explicit_without_rule_fallback(self):
        class BrokenAI:
            def analyze(self,blocks):raise ops.AIUnavailable('Model thử nghiệm không khả dụng.')
        self.app.state.ai=BrokenAI()
        doc=self.document()
        response=self.client.post('/api/documents/'+doc+'/analyze',json={})
        self.assertEqual(response.status_code,503)
        self.assertEqual(self.client.get('/api/documents/'+doc).json()['tasks'],[])

    def test_reserved_holdout_cannot_be_analyzed_but_manual_work_is_preserved(self):
        doc=self.document()
        with self.app.state.store.connect() as db:
            digest=db.execute('SELECT source_sha256 FROM documents WHERE id=?',(doc,)).fetchone()[0]
        reservation=self.directory/'reserved_holdout.json'
        reservation.write_text(json.dumps(dict(reserved_documents=[dict(document_id='reserved_synthetic',file_sha256=digest)])))
        self.app.state.holdout_reservation_path=reservation
        response=self.client.post('/api/documents/'+doc+'/analyze',json={})
        self.assertEqual(response.status_code,409)
        self.assertIsNone(self.client.get('/api/documents/'+doc).json()['analysis'])
        self.assertTrue(self.task(doc))
        self.assertEqual(self.client.get('/api/documents/'+doc+'/source').status_code,200)

    def test_routing_suggestion_is_optional_has_grounds_and_does_not_assign(self):
        complete = self.department('GROUNDS', functions='ngân sách, tài chính', authority='Căn cứ GIẢ ĐỊNH trong test', valid_from='2020-01-01')
        self.department('UNCONFIRMED', functions='ngân sách, tài chính')
        doc = self.document()
        tid = self.task(doc, title='Rà soát ngân sách')
        suggestion = self.client.get('/api/tasks/'+tid+'/routing-suggestions').json()
        self.assertEqual([c['department_id'] for c in suggestion['candidates']], [complete])
        self.assertEqual(suggestion['proposed_department_id'], complete)
        self.assertEqual(self.task_state(tid)['status'], 'draft')
        self.assertIsNone(self.task_state(tid)['department_id'])
        self.department('TIED', functions='ngân sách, tài chính', authority='Căn cứ GIẢ ĐỊNH khác', valid_from='2020-01-01')
        tied = self.client.get('/api/tasks/'+tid+'/routing-suggestions').json()
        self.assertTrue(tied['abstain'])
        self.assertEqual(tied['proposed_department_id'], '')


if __name__=='__main__':
    unittest.main()
