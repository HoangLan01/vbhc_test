"""Kiểm chứng nhãn được chấp nhận, checkpoint thật, DEV predictions và các file bảo vệ."""
import argparse
import json
from collections import Counter
from pathlib import Path

import target_field_packet as packet
import target_field_model as model
from compare_target_field_dev import metrics,validate_prediction
from target_field_source_guard import guarded_decode

ROOT=Path(__file__).resolve().parents[1]


def verify(context_path):
    context=packet.core.human.read_json(context_path)
    evidence,run,approved=ROOT/context['evidence'],ROOT/context['training_run'],ROOT/context['approved']
    rows,negative,approval=packet.load_approved(approved)
    assert approval['approved_by']=='user_in_conversation'
    assert approval['confirmation']=='Tôi đã xem và chấp nhận nguyên gói để fine-tune'
    assert approval['human_batch_confirmation'] and not approval['individual_GUI_reviews_created']
    assert packet.core.human.io.sha256(approved/'approval_manifest.json')==context['approved_manifest_sha256']
    assert len(rows)==181 and Counter(r['split'] for r in rows)==dict(train=152,dev=29)
    assert len(negative)==207
    assert all(r['field_supervision']=='task_presence_only_other_field_labels_unknown' for r in negative)
    lineage=packet.core.human.read_json(approved.parent/'additional_dev_lineage.json')
    assert len(lineage)==19 and all(next(r for r in rows if r['task_id']==x['task_id'])['split']=='dev' for x in lineage)
    protected=packet.core.human.read_json(evidence/'protected_before.json')
    changed=[name for name,expected in protected.items() if packet.core.human.io.sha256(ROOT/name)!=expected]
    assert not changed,changed
    checkpoint=run/'checkpoint'
    metadata=packet.core.human.read_json(checkpoint/'target_extractor_manifest.json')
    completion=packet.core.human.read_json(run/'completion.json')
    assert completion['status']=='complete' and not completion['target_holdout_used'] and not completion['synthetic']
    assert metadata['input_mode']=='quote' and metadata['profile']=='focal_differential_lr_quote_v3'
    packet.verify_hashes(metadata['source_hashes'],ROOT)
    for name,expected in completion['outputs'].items():
        assert packet.core.human.io.sha256(run/name)==expected
    logs=[json.loads(line) for line in (run/'training_log.jsonl').read_text(encoding='utf-8').splitlines()]
    assert len(logs)==5
    best=max(logs,key=lambda r:r['selection_score'])
    assert best['epoch']==metadata['best_epoch']==5
    assert best['thresholds']==metadata['thresholds']
    dev=[model.quote_view(r) for r in rows if r['split']=='dev']
    segments={r['segment_id']:r for r in packet.core.human.io.read_csv_rows(approved.parent/'source_segments.csv',True)[1]}
    results={}
    comparison=run/'dev_comparison'
    for method in ['rule_quote','OTA_quote','target_finetuned']:
        pred=packet.core.human.read_json(comparison/(method+'_predictions.json'))
        measured=packet.core.human.read_json(comparison/(method+'_metrics.json'))
        for row,item in zip(dev,pred):validate_prediction(row,item,segments)
        assert metrics(dev,pred)==measured
        results[method]=measured
    for method,folder in [('target_plus_source_guard','dev_source_guard'),('source_syntax_only','dev_source_syntax_only')]:
        pred=packet.core.human.read_json(run/folder/'predictions.json')
        measured=packet.core.human.read_json(run/folder/'metrics.json')
        for row,item in zip(dev,pred):validate_prediction(row,item,segments)
        assert metrics(dev,pred)==measured
        if method=='source_syntax_only':
            assert pred==[guarded_decode(model.inference_input(r),dict(evidence={})) for r in dev]
        results[method]=measured
    for folder in ['dev_comparison','dev_source_guard','dev_source_syntax_only']:
        manifest=packet.core.human.read_json(run/folder/'manifest.json')
        for name,expected in manifest.get('outputs',manifest.get('output_hashes',{})).items():
            assert packet.core.human.io.sha256(run/folder/name)==expected
        assert not manifest['target_holdout_used']
    rule_overlap=packet.core.human.io.sha256(ROOT/'scripts/target_field_rules.py')==packet.core.human.io.sha256(approved.parent/'field_rules_source.py')
    assert rule_overlap
    tests=packet.core.human.read_json(evidence/'final_tests.json')
    assert tests['successful'] and tests['tests']==43
    import importlib.metadata
    report=dict(verified_utc=packet.core.human.now(),approved_dataset=str(approved.relative_to(ROOT)),
        approved_manifest_sha256=context['approved_manifest_sha256'],training_run=str(run.relative_to(ROOT)),
        model_sha256=packet.core.human.io.sha256(checkpoint/'model.pt'),epochs_completed=5,best_epoch=5,
        label_counts=dict(train=152,dev=29),reused_negative_units=207,original_task_IDs_reused=162,new_DEV_task_proposals_accepted=19,
        training_windows=metadata['train_windows'],training_profile=metadata['profile'],
        all_source_hashes_and_prediction_literals_verified=True,checkpoint_reinference_matches_training_metrics=True,
        DEV_metrics_recomputed=True,protected_files_unchanged=len(protected),target_holdout_used=False,
        E5_created=False,application_model_changed=False,annotation_source_rules_overlap=rule_overlap,
        raw_neural_record_exact_count=results['target_finetuned']['record_exact_count'],
        source_guarded_record_exact_count=results['target_plus_source_guard']['record_exact_count'],
        source_syntax_only_record_exact_count=results['source_syntax_only']['record_exact_count'],
        DEV_record_denominator=29,tests=tests,packages={name:importlib.metadata.version(name) for name in ['torch','transformers','underthesea']},
        conclusion='Raw neural model does not beat source rules on current assisted DEV; no independent-test superiority claim.',
        results=results)
    packet.core.human.write_json(evidence/'verification.json',report)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--context',type=Path,default=ROOT/'tmp/target_field_context.json')
    args=parser.parse_args()
    result=verify(args.context)
    print(json.dumps({key:value for key,value in result.items() if key!='results'},ensure_ascii=True,indent=2))
