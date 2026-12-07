"""Sao chép checkpoint đã hoàn tất sang kho model; giữ nguyên run nghiên cứu."""
import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'apps/govdoc/backend'))
from ai_runtime import sha256


def deploy(run):
    run=run.resolve()
    if not run.is_relative_to((ROOT/'results/phobert_detection').resolve()):
        raise ValueError('Chỉ nghiệm thu run trong results/phobert_detection.')
    complete=json.loads((run/'completion.json').read_text(encoding='utf-8'))
    if complete['status']!='complete':
        raise ValueError('Run chưa hoàn tất.')
    source=run/'checkpoint'
    manifest=json.loads((source/'ai_manifest.json').read_text(encoding='utf-8'))
    if manifest['scope']!='TARGET_UNIT_DETECTION_DEV_NOT_E3_E4_E5':
        raise ValueError('Không triển khai checkpoint smoke.')
    for name,h in manifest['artifact_hashes'].items():
        if name!='ai_manifest.json' and sha256(source/name)!=h:
            raise ValueError('Checkpoint sai hash: '+name)
    destination=ROOT/'models/task_detector'/run.name
    if destination.exists():
        raise ValueError('Bản triển khai đã tồn tại; không ghi đè.')
    shutil.copytree(source,destination)
    # Phiên bản trainer đầu tiên vô tình đưa manifest cũ vào danh sách hash ở epoch sau.
    # Loại mục tự tham chiếu khi xuất bản; không thay trọng số/metric/run gốc.
    self_reference='ai_manifest.json' in manifest['artifact_hashes']
    manifest['artifact_hashes'].pop('ai_manifest.json',None)
    manifest['deployment_provenance']=dict(source_run=str(run.relative_to(ROOT)),
        source_manifest_sha256=sha256(source/'ai_manifest.json'),
        removed_legacy_self_hash=self_reference,weights_changed=False)
    (destination/'ai_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(destination.relative_to(ROOT))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    deploy(parser.parse_args().run)
