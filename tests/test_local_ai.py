"""Fixture tổng hợp cho AI; không tải model hoặc dùng nhãn TEST thật."""
import csv
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'apps/govdoc/backend'))
sys.path.insert(0,str(ROOT/'scripts'))
import ai_runtime as ai
import train_task_phobert as trainer
import deploy_task_checkpoint as deployer


class LocalAITests(unittest.TestCase):
    def test_full_finetune_includes_embeddings_while_partial_keeps_them_frozen(self):
        from types import SimpleNamespace
        class Block:
            def __init__(self):self.parameter=SimpleNamespace(requires_grad=False)
            def parameters(self):return [self.parameter]
        blocks=[Block() for _ in range(14)]
        model=SimpleNamespace(roberta=SimpleNamespace(encoder=SimpleNamespace(layer=blocks[1:13])),
                              classifier=blocks[13],parameters=lambda:[b.parameter for b in blocks])
        self.assertFalse(trainer.configure_trainable(model,2))
        self.assertFalse(blocks[0].parameter.requires_grad)
        self.assertEqual(sum(b.parameter.requires_grad for b in blocks),3)
        self.assertTrue(trainer.configure_trainable(model,12))
        self.assertTrue(all(b.parameter.requires_grad for b in blocks))

    def test_conditional_commune_score_and_e1_e2_oracle_are_distinct(self):
        prediction=ai.decode_probabilities([.6,.1,.3])
        self.assertEqual(prediction['pred_task_present'],'0')
        self.assertEqual(prediction['pred_commune_relevance'],'0')
        self.assertEqual(prediction['pred_commune_oracle'],'1')
        rows=[dict(gold_task_present='1',gold_commune_relevance='1',**prediction)]
        metrics=ai.metrics_for_rows(rows)
        self.assertEqual(metrics['E1']['fn'],1)
        self.assertEqual(metrics['E2_oracle']['tp'],1)

    def test_train_loader_validates_hashes_groups_and_excludes_test_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            gold=root/'data/annotations/gold_batch_01_units_approved_v2.csv'
            split=root/'data/splits/batch_01_unit_split.csv'
            def write(path,rows):
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open('w',encoding='utf-8-sig',newline='') as stream:
                    writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
                    writer.writeheader();writer.writerows(rows)
            gold_rows=[dict(document_id=k,annotation_unit_id=k,unit_text='Dữ liệu tổng hợp.',label_status='approved',
                            task_present='0',commune_relevance='0') for k in ['d1','d2','d3']]
            gold_rows[2].update(task_present='FORBIDDEN_TEST_LABEL',label_status='not_read')
            split_rows=[dict(document_id=k,split=s,family_id=k,split_group_id=k) for k,s in [('d1','train'),('d2','dev'),('d3','test')]]
            write(gold,gold_rows);write(split,split_rows)
            def lock():
                gold.with_suffix('.manifest.json').write_text(json.dumps(dict(approved_sha256=ai.sha256(gold),split_sha256=ai.sha256(split))))
                split.with_suffix('.manifest.json').write_text(json.dumps(dict(split_sha256=ai.sha256(split))))
            lock()
            loaded,_=trainer.load_train_dev(root)
            self.assertEqual({k:len(v) for k,v in loaded.items()},{'train':1,'dev':1})
            split_rows[1]['family_id']='d1';write(split,split_rows);lock()
            with self.assertRaises(ValueError):trainer.load_train_dev(root)
            split_rows[1]['family_id']='d2';write(split,split_rows);lock()
            with gold.open('a') as stream:stream.write('\n')
            with self.assertRaises(ValueError):trainer.load_train_dev(root)

    def test_smoke_checkpoint_cannot_be_used_as_operational_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/'ai_manifest.json').write_text(json.dumps(dict(scope='SMOKE_NON_RESEARCH')))
            with self.assertRaises(ValueError):ai.PhoBERTDetector(path)

    def test_deployment_checks_weights_and_preserves_original_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            run=root/'results/phobert_detection/synthetic_run'
            checkpoint=run/'checkpoint'
            checkpoint.mkdir(parents=True)
            weights=checkpoint/'model.safetensors'
            weights.write_bytes(b'SYNTHETIC_NON_MODEL_TEST_BYTES')
            (run/'completion.json').write_text(json.dumps(dict(status='complete')))
            original=dict(scope='TARGET_UNIT_DETECTION_DEV_NOT_E3_E4_E5',artifact_hashes={
                'model.safetensors':ai.sha256(weights),'ai_manifest.json':'legacy_previous_manifest_hash'})
            manifest=checkpoint/'ai_manifest.json'
            manifest.write_text(json.dumps(original))
            digest=ai.sha256(manifest)
            with patch.object(deployer,'ROOT',root):
                deployer.deploy(run)
                deployed=root/'models/task_detector/synthetic_run'
                self.assertEqual(ai.sha256(deployed/'model.safetensors'),ai.sha256(weights))
                self.assertEqual(ai.sha256(manifest),digest)
                fixed=json.loads((deployed/'ai_manifest.json').read_text(encoding='utf-8'))
                self.assertNotIn('ai_manifest.json',fixed['artifact_hashes'])
                with self.assertRaises(ValueError):deployer.deploy(run)

    def test_tampered_checkpoint_is_rejected_before_loading_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/'weights').write_bytes(b'bad')
            (path/'ai_manifest.json').write_text(json.dumps(dict(scope='TARGET_UNIT_DETECTION_DEV_NOT_E3_E4_E5',
                artifact_hashes={'weights':'wrong_hash'})))
            with self.assertRaises(ValueError):ai.PhoBERTDetector(path)

    def test_proposals_keep_source_and_filter_commune_but_do_not_use_action_regex(self):
        class Detector:
            manifest={'scope':'synthetic_test','max_length':128}
            def tokenizer(self,text):return {'input_ids':text.split()}
            def predict(self,texts):
                return [ai.decode_probabilities(p) for p in [[.1,.1,.8],[.1,.8,.1]]]
        runtime=ai.LocalAI(config={'detection':'phobert'})
        runtime.detector=Detector()
        blocks=[dict(location='Trang 1',text='Phòng mẫu có trách nhiệm lập  danh mục hồ sơ.\nCơ quan khác chịu trách nhiệm đối với nội dung còn lại.')]
        result=runtime.analyze(blocks)
        self.assertEqual(len(result['tasks']),1)
        self.assertIn(result['tasks'][0]['source_quote'],blocks[0]['text'])
        self.assertIn('lập  danh mục',result['tasks'][0]['content'])
        self.assertEqual(result['method'],'phobert_partial_finetune_unit_v1')
        self.assertEqual(len(result['metadata']['prediction_units']),2)

    def test_long_sources_are_partitioned_without_changing_quote_or_losing_tail(self):
        text='  Từ một  đến hai ba bốn năm sáu bảy tám chín mười. '
        parts=ai.split_source_text(text,lambda s:len(s.split())<=3)
        self.assertEqual([w for p in parts for w in p['text'].split()],text.split())
        self.assertTrue(all(text[p['start']:p['end']]==p['text'] for p in parts))
        with self.assertRaises(ValueError):ai.split_source_text('x'*100,lambda s:len(s)<10)

    def test_embedding_filters_authority_dates_and_abstains_on_close_scores(self):
        class Encoder:
            def encode(self,texts):return [[1.,0.] for _ in texts]
        deps=[dict(id='A',name='Đơn vị GIẢ ĐỊNH',functions='Lĩnh vực GIẢ ĐỊNH',authority='Căn cứ test',
                   active=1,valid_from='2020-01-01',valid_to=''),
              dict(id='B',name='Khác',functions='Khác',authority='',active=1,valid_from='2020-01-01',valid_to='')]
        result=ai.rank_departments(dict(content='Nội dung tổng hợp'),deps,'2026-12-07',Encoder())
        self.assertFalse(result['abstain'])
        self.assertEqual(result['proposed_department_id'],'A')
        deps[1]['authority']='Căn cứ test B'
        result=ai.rank_departments(dict(content='Nội dung tổng hợp'),deps,'2026-12-07',Encoder())
        self.assertTrue(result['abstain'])
        self.assertEqual(result['proposed_department_id'],'')
        deps[0]['valid_to']='2020-12-31';deps[1]['authority']=''
        self.assertEqual(ai.rank_departments(dict(content='Tổng hợp'),deps,'2026-12-07',Encoder())['candidates'],[])

    def test_local_rule_mode_and_status_require_no_models(self):
        runtime=ai.LocalAI(config={})
        result=runtime.analyze([dict(location='Dòng 1',text='Rà soát hồ sơ và hoàn thành trước ngày 20/12/2026.')])
        self.assertEqual(result['method'],'local_rules_v1')
        self.assertEqual(len(result['tasks']),1)
        self.assertEqual(runtime.status()['detection'],'rules')


if __name__=='__main__':unittest.main()
