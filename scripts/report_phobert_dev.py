"""Xuất bảng DEV từ prediction đã lưu; không chạy mô hình hoặc mở TEST."""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'apps/govdoc/backend'))
from ai_runtime import metrics_for_rows,sha256


def report(run):
    run=run.resolve()
    if not run.is_relative_to((ROOT/'results/phobert_detection').resolve()):
        raise ValueError('Run nằm ngoài thư mục kết quả PhoBERT.')
    manifest=json.loads((run/'run_manifest.json').read_text(encoding='utf-8'))
    complete=json.loads((run/'completion.json').read_text(encoding='utf-8'))
    if manifest['scope']!='TARGET_UNIT_DETECTION_DEV_NOT_E3_E4_E5' or complete['status']!='complete':
        raise ValueError('Không xuất kết quả nghiên cứu từ smoke/run chưa hoàn tất.')
    for name,h in complete['outputs'].items():
        if sha256(run/name)!=h:
            raise ValueError('Artifact kết quả bị thay đổi: '+name)
    best=json.loads((run/'best_dev_metrics.json').read_text(encoding='utf-8'))
    prediction=run/f'dev_predictions_epoch_{best["epoch"]}.json'
    rows=json.loads(prediction.read_text(encoding='utf-8'))
    metrics=metrics_for_rows(rows)
    if metrics!=best['metrics']:
        raise ValueError('Metric không khớp prediction đã lưu.')
    output=run/'metrics_for_paper.csv'
    if output.exists():
        raise ValueError('Bảng đã có; không ghi đè.')
    values=[dict(task=key,split='DEV',epoch=best['epoch'],**value,
                 interpretation='unit_detection_not_end_to_end' if key=='E1' else 'gold_task_oracle_not_end_to_end') for key,value in metrics.items()]
    with output.open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(values[0]))
        writer.writeheader();writer.writerows(values)
    (run/'report_manifest.json').write_text(json.dumps(dict(prediction_sha256=sha256(prediction),
        gold_sha256=manifest['source_hashes']['gold'],split_sha256=manifest['source_hashes']['split'],
        output_sha256=sha256(output),test_used=False),indent=2),encoding='utf-8')
    print(json.dumps(values,ensure_ascii=True,indent=2))
    print(str(output.relative_to(ROOT)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    report(parser.parse_args().run)
