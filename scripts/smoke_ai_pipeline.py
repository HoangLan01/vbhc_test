"""Smoke HTTP với model thật và văn bản tổng hợp; không phải đánh giá nghiên cứu."""
import base64
import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'apps/govdoc/backend'))
from ai_runtime import LocalAI
from govdoc_api import create_app


def main():
    from fastapi.testclient import TestClient
    import psutil
    started=time.monotonic()
    runtime=LocalAI()
    with tempfile.TemporaryDirectory() as tmp, TestClient(create_app(Path(tmp),ai=runtime)) as client:
        def post(path,payload):
            response=client.post('/api'+path,json=payload)
            if response.status_code!=200:
                raise RuntimeError(str(response.status_code)+' '+response.text)
            return response.json()
        setup=post('/setup',dict(username='synthetic_admin',password='synthetic-password-1234'))
        client.headers['x-csrf-token']=setup['csrf']
        for code,name,functions in [('TEST_KT','Đơn vị kinh tế GIẢ ĐỊNH','ngân sách, tài chính, kinh tế'),
                                    ('TEST_MT','Đơn vị môi trường GIẢ ĐỊNH','môi trường, vệ sinh, thu gom rác')]:
            post('/departments',dict(code=code,name=name,functions=functions,authority='Căn cứ GIẢ ĐỊNH chỉ dùng smoke',valid_from='2020-01-01'))
        text='Yêu cầu UBND phường rà soát ngân sách, tổng hợp báo cáo trước ngày 20/12/2026.\nUBND phường triển khai thu gom rác, vệ sinh môi trường trên địa bàn.'
        doc=post('/documents',dict(title='Tài liệu TỔNG HỢP kiểm thử AI',filename='synthetic.txt',content_base64=base64.b64encode(text.encode()).decode()))['id']
        analysis=post('/documents/'+doc+'/analyze',{})
        view=client.get('/api/documents/'+doc).json()
        if not view['tasks']:
            post('/documents/'+doc+'/tasks',dict(title='Công việc TỔNG HỢP bổ sung để kiểm tra routing',content='Rà soát ngân sách và tổng hợp báo cáo.'))
            view=client.get('/api/documents/'+doc).json()
        task=view['tasks'][0]
        suggestion=post('/tasks/'+task['id']+'/routing-suggestions',{})
        assert suggestion['method']=='multilingual_minilm_cosine_v1'
        assert analysis['method']=='phobert_partial_finetune_unit_v1'
        assert client.get('/api/documents/'+doc+'/source').status_code==200
        with create_app(Path(tmp)).state.store.connect() as db:
            stored=json.loads(db.execute('SELECT output_json FROM analyses WHERE document_id=?',(doc,)).fetchone()[0])
            assert stored['metadata']['classifier_manifest']['base_revision']
            assert len(db.execute('SELECT * FROM task_ai_suggestions').fetchall())==1
        report=dict(scope='SYNTHETIC_HTTP_MODEL_SMOKE_NOT_RESEARCH',status='passed',
            method=analysis['method'],machine_proposals=analysis['created_tasks'],routing_method=suggestion['method'],
            routing_candidates=len(suggestion['candidates']),routing_abstain=suggestion['abstain'],
            whole_smoke_seconds=time.monotonic()-started,rss_gb=psutil.Process().memory_info().rss/2**30,
            production_data_modified=False,external_inference_calls=False)
    output=ROOT/'evidence/ai_smoke'/f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S_%f}.json'
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report),flush=True)
    print('Evidence: '+str(output.relative_to(ROOT)),flush=True)


if __name__=='__main__':main()
