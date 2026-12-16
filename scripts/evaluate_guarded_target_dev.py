"""Đánh giá DEV decoder ràng buộc nguồn; công bố rõ trùng luật hỗ trợ annotation, không là test độc lập."""
import argparse
import json
from pathlib import Path

import target_field_packet as packet
import target_field_model as model
from target_field_source_guard import guarded_decode
from compare_target_field_dev import metrics,validate_prediction

ROOT=Path(__file__).resolve().parents[1]


def run(approved,checkpoint,output):
    approved,checkpoint,output=approved.resolve(),checkpoint.resolve(),output.resolve()
    if output.exists() or not output.is_relative_to(ROOT/'results'):
        raise ValueError('Cần thư mục output mới trong results.')
    rows,_,_=packet.load_approved(approved)
    metadata=packet.core.human.read_json(checkpoint/'target_extractor_manifest.json')
    completion=packet.core.human.read_json(checkpoint.parent/'completion.json')
    if completion.get('status')!='complete':raise ValueError('Target run chưa complete.')
    packet.verify_hashes(metadata['source_hashes'],ROOT)
    dev=[model.quote_view(r) for r in rows if r['split']=='dev']
    raw_path=checkpoint.parent/f'dev_predictions_epoch_{metadata["best_epoch"]}.json'
    raw=packet.core.human.read_json(raw_path)
    if len(raw)!=len(dev) or any(r['task_id']!=p['task_id'] for r,p in zip(dev,raw)):
        raise ValueError('Prediction/DEV không khớp ID.')
    predictions=[guarded_decode(model.inference_input(r),p) for r,p in zip(dev,raw)]
    segments={r['segment_id']:r for r in packet.core.human.io.read_csv_rows(approved.parent/'source_segments.csv',True)[1]}
    for row,pred in zip(dev,predictions):validate_prediction(row,pred,segments)
    result=metrics(dev,predictions)
    output.mkdir(parents=True,exist_ok=False)
    for name,value in [('predictions.json',predictions),('metrics.json',result)]:
        with (output/name).open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2)
    overlap=packet.core.human.io.sha256(ROOT/'scripts/target_field_rules.py')==packet.core.human.io.sha256(approved.parent/'field_rules_source.py')
    paths=[ROOT/'scripts/target_field_source_guard.py',Path(__file__),raw_path,checkpoint/'target_extractor_manifest.json',approved/'approval_manifest.json']
    manifest=dict(created_utc=packet.core.human.now(),scope='DEV_ONLY_SOURCE_GUARDED_NEURAL_EXTRACTION',
        target_holdout_used=False,independent_test=False,source_rule_code_same_as_annotation_assistance=overlap,
        annotation_assistance_bias_must_be_disclosed=True,raw_neural_predictions_preserved=True,
        source_hashes={str(p.relative_to(ROOT)):packet.core.human.io.sha256(p) for p in paths},
        output_hashes={p.name:packet.core.human.io.sha256(p) for p in output.iterdir() if p.is_file()})
    with (output/'manifest.json').open('x',encoding='utf-8') as stream:json.dump(manifest,stream,ensure_ascii=False,indent=2)
    print(json.dumps(result,ensure_ascii=True,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approved',type=Path,required=True)
    parser.add_argument('--checkpoint',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();run(args.approved,args.checkpoint,args.output)
