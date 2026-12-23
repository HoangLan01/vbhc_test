"""Smoke HTTP model thật trên tài liệu tổng hợp, DB tạm; không phải điểm E5."""
import base64
import hashlib
import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/govdoc/backend'))
from govdoc_api import create_app
from research_runtime import ResearchAI


def main():
    from fastapi.testclient import TestClient
    started = time.monotonic()
    runtime = ResearchAI()
    with tempfile.TemporaryDirectory() as tmp, TestClient(create_app(Path(tmp), ai=runtime)) as client:
        def post(path, body):
            response = client.post('/api' + path, json=body)
            if response.status_code != 200:
                raise RuntimeError(f'HTTP {response.status_code}: {response.text}')
            return response.json()
        setup = post('/setup', dict(username='synthetic_admin', password='synthetic-password-1234'))
        client.headers['x-csrf-token'] = setup['csrf']
        departments = {}
        for code in runtime.config['department_codes'].values():
            departments[code] = post('/departments', dict(code=code, name='Đơn vị GIẢ ĐỊNH ' + code,
                functions='Mô tả GIẢ ĐỊNH chỉ dùng smoke', authority='Căn cứ GIẢ ĐỊNH chỉ dùng smoke',
                valid_from='2020-01-01'))['id']
        text = ('Yêu cầu UBND phường rà soát ngân sách, tổng hợp báo cáo trước ngày 20/12/2026.\n'
                'UBND phường triển khai thu gom rác, vệ sinh môi trường trên địa bàn.')
        print(json.dumps(dict(phase='inference', synthetic=True)), flush=True)
        # Đi đúng đường giao diện: tiếp nhận -> job nền -> theo dõi tiến độ.
        intake = post('/documents', dict(title='Văn bản TỔNG HỢP smoke pipeline', filename='synthetic.txt',
            content_base64=base64.b64encode(text.encode()).decode(), auto_analyze=True, background=True))
        doc, phases = intake['id'], []
        assert 'analysis_job' in intake, intake
        while True:
            job = client.get('/api/documents/' + doc + '/analysis-job').json()
            if not phases or phases[-1] != job['phase']:
                phases.append(job['phase'])
            if job['status'] in {'completed', 'failed'}:
                break
            if time.monotonic() - started > 600:
                raise RuntimeError('Job phân tích nền quá 10 phút.')
            time.sleep(.2)
        assert job['status'] == 'completed', job
        analysis = job['result']
        view = client.get('/api/documents/' + doc).json()
        assert analysis['method'] == 'phobert_structured_span_v2_trial'
        assert view['tasks'], 'Detector không tạo đề xuất trên nguồn tổng hợp; không thêm task giả để báo đạt.'
        task = view['tasks'][0]
        endpoint = '/api/tasks/' + task['id']
        proposal = client.get(endpoint + '/machine-proposal').json()
        assert proposal['extractor']['architecture'] == 'structured_span_v2'
        suggestion = task['routing_suggestion']
        assert suggestion['method'] == 'task_hybrid_constraints_v1_trial'
        assert not suggestion['missing_unit_ids']
        assert analysis['routed_suggestions'] > 0 and not suggestion['abstain']
        assert client.get('/api/tasks').json()[0]['department_id'] is None
        # Quyết định nghiệp vụ mô phỏng riêng, không chấp nhận nhãn nghiên cứu.
        assert suggestion['proposed_department_id'] in departments.values()
        post('/users', dict(username='synthetic_staff', password='synthetic-password-1234',
            display_name='Chuyên viên GIẢ ĐỊNH', role='staff', department_id=suggestion['proposed_department_id']))
        # Xác nhận hàng loạt mọi gợi ý duy nhất (đường chính trên giao diện), vẫn do người bấm.
        confirmable = [t for t in view['tasks'] if t['routing_suggestion'] and not t['routing_suggestion']['abstain']]
        bulk = post('/documents/' + doc + '/dispatch-suggested', dict(note='Quyết định GIẢ ĐỊNH trong smoke.',
            items=[dict(task_id=t['id'], version=t['version'], suggestion_id=t['routing_suggestion']['suggestion_id'],
                        department_id=t['routing_suggestion']['proposed_department_id']) for t in confirmable]))
        assert bulk['dispatched'] == len(confirmable) and task in confirmable
        def current():
            return next(t for t in client.get('/api/tasks').json() if t['id'] == task['id'])
        with TestClient(client.app) as worker:
            login = worker.post('/api/login', json=dict(username='synthetic_staff', password='synthetic-password-1234')).json()
            worker.headers['x-csrf-token'] = login['csrf']
            uid = login['user']['id']
            post('/tasks/' + task['id'] + '/assign', dict(version=current()['version'], user_id=uid,
                note='Phân công GIẢ ĐỊNH.'))
            for action in ['start', 'submit']:
                response = worker.post(endpoint + '/transition', json=dict(version=current()['version'],
                    action=action, note='Kết quả GIẢ ĐỊNH.'))
                assert response.status_code == 200, response.text
            post('/tasks/' + task['id'] + '/transition', dict(version=current()['version'], action='return', note='Bổ sung GIẢ ĐỊNH.'))
            for action in ['start', 'submit']:
                response = worker.post(endpoint + '/transition', json=dict(version=current()['version'],
                    action=action, note='Kết quả bổ sung GIẢ ĐỊNH.'))
                assert response.status_code == 200, response.text
        post('/tasks/' + task['id'] + '/transition', dict(version=current()['version'], action='approve', note='Nghiệm thu GIẢ ĐỊNH.'))
        assert current()['status'] == 'completed'
        assert client.get(endpoint + '/machine-proposal').json() == proposal
        history = client.get('/api/documents/' + doc + '/history').json()
        assert any(e['action'] == 'task_return' for e in history)
        status = client.get('/api/ai/status').json()
        report = dict(status='passed', scope='SYNTHETIC_HTTP_REAL_MODELS_NOT_RESEARCH_METRIC',
            method=analysis['method'], machine_proposals=analysis['created_tasks'],
            detector_checkpoint=status['checkpoint'], detector_scope=status['detector_scope'],
            background_job_phases=phases,
            extractor_manifest_sha256=proposal['extractor']['manifest_sha256'],
            routing_method=suggestion['method'], routing_abstain=suggestion['abstain'],
            bulk_confirmed=bulk['dispatched'],
            workflow='intake_background_analyze_route_bulk_confirm_assign_start_submit_return_resubmit_approve',
            final_status=current()['status'], original_prediction_preserved=True,
            production_data_modified=False, external_inference_calls=False,
            seconds=round(time.monotonic() - started, 3))
    # Kiểm lại source/artifact lượt E5 đã khóa; adapter không sửa code E5/model/gold.
    sys.path.insert(0, str(ROOT / 'scripts'))
    import e5_pipeline
    frozen = ROOT / 'results/e5_pipeline/20261217_frozen_v1'
    lock = json.loads((frozen / 'selection_lock.json').read_text(encoding='utf-8'))
    e5_pipeline.check(lock['source_hashes'])
    completion = json.loads((frozen / 'completion.json').read_text(encoding='utf-8'))
    assert all(hashlib.sha256((frozen / name).read_bytes()).hexdigest() == digest for name, digest in completion['outputs'].items())
    report.update(frozen_e5_source_hashes_verified=len(lock['source_hashes']), frozen_e5_artifacts_preserved=True)
    output = ROOT / 'evidence/research_app_smoke' / f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S_%f}.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report), flush=True)
    print('Evidence: ' + str(output.relative_to(ROOT)), flush=True)


if __name__ == '__main__':
    main()
