"""Kiểm thử HTTP với dữ liệu tổng hợp, không đọc dữ liệu công vụ hay nhãn TEST."""
import base64
import copy
import json
import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import task_review_web as web
import test_task_workbench as fixtures


class WebTests(unittest.TestCase):
    # Chỉ dùng lại dữ liệu fixture; không chạy lặp các test lõi.
    def setUp(self):
        fixtures.SessionTests.setUp(self)
        cfg = self.root / 'config'
        cfg.mkdir()
        (cfg / 'units_DRAFT_REVIEW.json').write_text(json.dumps(self.config), encoding='utf-8')
        (cfg / 'units.json').write_text(json.dumps(self.config), encoding='utf-8')
        self.app = web.create_app(self.root)
        self.client = TestClient(self.app)
        response = self.client.post('/api/setup', json={'username': 'admin', 'password': 'test-admin-password'})
        self.assertEqual(response.status_code, 200, response.text)
        self.client.headers['x-csrf-token'] = response.json()['csrf']
        self.sid = self.path.name

    def tearDown(self):
        self.client.close()
        fixtures.SessionTests.tearDown(self)

    def account(self, name, role, unit=''):
        response = self.client.post('/api/users', json=dict(username=name, password='test-user-password',
            display_name=name, role=role, unit_id=unit))
        self.assertEqual(response.status_code, 200, response.text)
        client = TestClient(self.app)
        result = client.post('/api/login', json={'username': name, 'password': 'test-user-password'})
        self.assertEqual(result.status_code, 200, result.text)
        client.headers['x-csrf-token'] = result.json()['csrf']
        self.addCleanup(client.close)
        return client, result.json()['user']['id']

    def act(self, action, **kwargs):
        state = self.client.get('/api/sessions/' + self.sid).json()
        task = state['tasks'][0]
        payload = dict(action=action, revision=state['revision'], task_id=task['task_id'], rationale='Lý do kiểm thử.')
        payload.update(kwargs)
        response = self.client.post('/api/sessions/' + self.sid + '/actions', json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def confirmed_session(self):
        config = copy.deepcopy(self.config)
        config.update(confirmed=True, catalog_complete=True, confirmed_by='TEST')
        config['units'][0]['valid_from'] = '2026-01-01'
        self.config_path.write_text(json.dumps(config), encoding='utf-8')
        self.path = web.wb.prepare_session('d1', self.config_path, False, self.root)
        self.sid = self.path.name
        self.confirm_and_route()
        return self.client.get('/api/sessions/' + self.sid).json()

    def confirm_and_route(self):
        state = self.client.get('/api/sessions/' + self.sid).json()
        task = state['tasks'][0]
        self.act('confirm', fields=task['fields'], segment_ids=['s1'])
        self.act('suggest_route', as_of='2026-12-04')
        return self.act('decide_route', unit_id='U1')

    def test_auth_csrf_origin_password_storage_and_logout(self):
        other = TestClient(self.app)
        self.addCleanup(other.close)
        self.assertEqual(other.get('/api/sessions').status_code, 401)
        self.assertEqual(self.client.post('/api/setup', json=dict(username='admin2', password='test-password-123')).status_code, 409)
        self.assertEqual(self.client.post('/api/logout', headers={'x-csrf-token': ''}).status_code, 403)
        self.assertEqual(self.client.get('/api/me', headers={'origin': 'https://evil.example'}).status_code, 403)
        self.assertEqual(self.client.get('/api/me', headers={'host': 'evil.example'}).status_code, 403)
        self.assertEqual(other.post('/api/login', json=dict(username='admin', password='wrong-password')).status_code, 401)
        with self.app.state.store.db() as db:
            password = db.execute('SELECT password FROM users').fetchone()[0]
            token_hash = db.execute('SELECT token_hash FROM logins').fetchone()[0]
        self.assertNotIn('test-admin-password', password)
        self.assertNotEqual(token_hash, self.client.cookies.get(web.COOKIE))
        self.assertEqual(self.client.post('/api/logout').status_code, 200)
        self.assertEqual(self.client.get('/api/me').status_code, 401)

    def test_review_conflict_lock_export_and_draft_assignment_guard(self):
        staff, staff_id = self.account('staff', 'staff', 'U1')
        state = self.confirm_and_route()
        task = state['tasks'][0]
        self.assertEqual(task['routing_decision']['final_unit'], '')
        route = f'/api/sessions/{self.sid}/tasks/{task["task_id"]}/assign'
        response = self.client.post(route, json=dict(revision=state['revision'], user_id=staff_id, rationale='Giao thử.'))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(staff.get('/api/sessions').json(), [])
        self.assertEqual(staff.get(f'/api/sessions/{self.sid}/source').status_code, 404)
        payload = dict(revision=0, action='delete', task_ids=[task['task_id']], rationale='Xóa thử.')
        self.assertEqual(self.client.post(f'/api/sessions/{self.sid}/actions', json=payload).status_code, 409)
        lock = web.wb.io.acquire_lock(self.path / 'review.json')
        try:
            self.assertEqual(self.client.post(f'/api/sessions/{self.sid}/actions', json=payload).status_code, 400)
        finally:
            web.wb.io.release_lock(lock)
        exported = self.client.get(f'/api/sessions/{self.sid}/export')
        self.assertEqual(exported.status_code, 200)
        self.assertEqual(exported.json()['research_status'], 'WORKBENCH_EXPORT_NOT_GOLD')

    def test_department_task_permissions_workflow_and_invalidation(self):
        manager, _ = self.account('manager', 'manager', 'U1')
        staff, staff_id = self.account('staff', 'staff', 'U1')
        other, other_id = self.account('other', 'staff', 'U1')
        state = self.confirmed_session()
        tid = state['tasks'][0]['task_id']
        base = f'/api/sessions/{self.sid}'
        self.assertEqual(manager.get(base).status_code, 200)
        self.assertEqual(staff.get(base).status_code, 404)
        self.assertEqual(staff.get('/api/documents').status_code, 403)
        self.assertEqual(manager.post(base + '/actions', json=dict(revision=state['revision'], action='delete', task_ids=[tid], rationale='Kiểm thử')).status_code, 403)
        assignment = dict(revision=state['revision'], user_id=staff_id, rationale='Giao đúng phòng.')
        self.assertEqual(manager.post(base + f'/tasks/{tid}/assign', json=assignment).status_code, 200)
        self.assertEqual(manager.post(base + f'/tasks/{tid}/assign', json=assignment).status_code, 409)
        self.assertEqual(staff.get(base + '/source').status_code, 200)
        self.assertEqual(other.get(base + '/source').status_code, 404)
        self.assertEqual(other.get(base + '/export').status_code, 404)
        self.assertEqual(other.post(base + f'/tasks/{tid}/progress', json=dict(version=1, status='in_progress', note='Không được phép.')).status_code, 404)
        for version, status, client in [(1,'in_progress',staff),(2,'submitted',staff)]:
            r=client.post(base + f'/tasks/{tid}/progress', json=dict(version=version, status=status, note='Kết quả tổng hợp.'))
            self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(staff.post(base + f'/tasks/{tid}/progress', json=dict(version=3, status='completed', note='Tự duyệt.')).status_code, 403)
        self.assertEqual(manager.post(base + f'/tasks/{tid}/progress', json=dict(version=2, status='completed', note='Phiên cũ.')).status_code, 409)
        self.assertEqual(manager.post(base + f'/tasks/{tid}/progress', json=dict(version=3, status='completed', note='Đã nghiệm thu.')).status_code, 200)
        task=state['tasks'][0]
        self.act('edit', fields=task['fields'], segment_ids=['s1'])
        self.assertEqual(staff.get(base).status_code, 404)
        self.assertEqual(manager.get(base).status_code, 404)
        history=self.client.get(base+'/audit').json()
        self.assertTrue(any(e['action']=='assign' for e in history['workflow_events']))
        rerouted = self.confirm_and_route()
        reassigned = manager.post(base + f'/tasks/{tid}/assign', json=dict(
            revision=rerouted['revision'], assignment_version=0, user_id=staff_id, rationale='Giao lại sau thay đổi.'))
        self.assertEqual(reassigned.status_code, 200, reassigned.text)
        self.assertEqual(staff.get(base).json()['tasks'][0]['assignment']['version'], 5)
        with self.app.state.store.db() as db:
            with self.assertRaises(Exception):
                db.execute('DELETE FROM events')

    def test_test_upload_is_blocked_and_operational_upload_preserves_research(self):
        before = {p: web.wb.io.sha256(self.root / p) for p in ['data/splits/batch_01_unit_split.csv',
                  'data/processed/candidate_segments.csv', 'data/processed/documents_manifest.csv']}
        raw = (self.root/'data/raw/synthetic.txt').read_bytes()
        payload = dict(filename='test.txt', content_base64=base64.b64encode(raw).decode(), preview_draft=True)
        self.assertEqual(self.client.post('/api/uploads', json=payload).status_code, 403)
        payload['content_base64']=base64.b64encode('Rà soát ngân sách trước ngày 20/12/2026.'.encode()).decode()
        response=self.client.post('/api/uploads', json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        sid=response.json()['session_id']
        uploaded=self.client.get('/api/sessions/'+sid).json()
        self.assertTrue(uploaded['document_id'].startswith('LOCAL_'))
        self.assertEqual(len(uploaded['tasks']), 1)
        self.assertEqual(before, {p: web.wb.io.sha256(self.root / p) for p in before})
        self.assertEqual(self.client.post('/api/sessions', json=dict(document_id='test_doc')).status_code, 400)
        self.assertEqual(self.client.get('/api/sessions/..%2f..%2fconfig/source').status_code, 404)

    def test_multiple_tasks_share_source_but_not_staff_access(self):
        extra = copy.deepcopy(self.config)
        extra['units'].append(dict(extra['units'][0], unit_id='U2', unit_name='Phòng giả định khác'))
        (self.root/'config/units_DRAFT_REVIEW.json').write_text(json.dumps(extra), encoding='utf-8')
        staff, staff_id = self.account('staff', 'staff', 'U1')
        outsider, _ = self.account('outsider', 'manager', 'U2')
        state = self.confirmed_session()
        first = state['tasks'][0]['task_id']
        self.act('add', texts=['Gửi báo cáo tổng hợp.'], segment_ids=['s1'])
        state = self.client.get('/api/sessions/'+self.sid).json()
        base = '/api/sessions/'+self.sid
        response = self.client.post(base+f'/tasks/{first}/assign', json=dict(
            revision=state['revision'], user_id=staff_id, rationale='Giao riêng nhiệm vụ đầu.'))
        self.assertEqual(response.status_code, 200, response.text)
        visible = staff.get(base).json()
        self.assertEqual([t['task_id'] for t in visible['tasks']], [first])
        self.assertEqual(len(visible['segments']), len(state['segments']))
        self.assertEqual(len(staff.get(base+'/export').json()['tasks']), 1)
        self.assertEqual(outsider.get(base).status_code, 404)
        self.assertEqual(outsider.get(base+'/source').status_code, 404)
        self.assertEqual(outsider.get(base+'/audit').status_code, 404)
        with self.app.state.store.db() as db:
            db.execute('UPDATE logins SET expires=0 WHERE user_id=?', (staff_id,))
        self.assertEqual(staff.get(base).status_code, 401)


if __name__ == '__main__':
    unittest.main()
