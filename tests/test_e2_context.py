"""Kiểm thử tổng hợp cho ngữ cảnh chủ thể và tính độc lập của E2."""
import sys
import unittest
import tempfile
import json
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import e2_context as context
from train_e2_context import balanced_accuracy,load_fixed_e1
from ai_runtime import sha256


def segment(key,text,document='d1'):
    return dict(segment_id=key,document_id=document,segment_text=text,source_location='page:1/block:'+key)


def unit(key,text):
    return dict(annotation_unit_id='u1',document_id='d1',member_segment_ids=key,unit_text=text)


class ContextTests(unittest.TestCase):
    def test_embedded_latest_actor_overrides_old_commune_heading(self):
        rows=[segment('s1','a) Chủ tịch UBND các phường, xã: Rà soát hồ sơ.'),
              segment('s2','Tiếp tục xử lý. b) Sở Khoa học và Công nghệ: Có ý kiến về kỹ thuật.'),
              segment('s3','- Hướng dẫn, kiểm tra công trình theo quy định.')]
        result=context.build_context(unit('s3',rows[-1]['segment_text']),rows)
        self.assertTrue(result['actor_heading'].startswith('b) Sở'))
        self.assertEqual(result['heading_reference']['segment_id'],'s2')
        self.assertNotIn('a) Chủ tịch',result['context_text'])

    def test_future_heading_and_other_document_cannot_leak_into_context(self):
        rows=[segment('s1','Giao cơ quan thực hiện nhiệm vụ.'),segment('s2','a) UBND các xã, phường:')]
        result=context.build_context(unit('s1',rows[0]['segment_text']),rows)
        self.assertEqual(result['actor_heading'],'')
        self.assertNotIn('UBND',result['context_text'])
        with self.assertRaises(ValueError):context.build_context(unit('s1',rows[0]['segment_text']),rows+[segment('s3','Khác','d2')])

    def test_new_generic_section_stops_old_actor_inheritance(self):
        rows=[segment('s1','1. Giao UBND các xã, phường:'),segment('s2','II. NHIỆM VỤ KHÁC'),segment('s3','Rà soát các hồ sơ tồn đọng.')]
        result=context.build_context(unit('s3',rows[-1]['segment_text']),rows)
        self.assertEqual(result['actor_heading'],'')

    def test_source_identity_preserved_and_labels_do_not_affect_context(self):
        rows=[segment('s1','1. Đối với UBND các xã, phường:'),segment('s2','Tổng hợp kết quả thực hiện.')]
        original=unit('s2',rows[-1]['segment_text'])
        a=context.build_context(dict(original,commune_relevance='0'),rows)
        b=context.build_context(dict(original,commune_relevance='1'),rows)
        self.assertEqual(a,b)
        self.assertEqual(a['task_text'],rows[-1]['segment_text'])
        reference=a['heading_reference']
        self.assertEqual(rows[0]['segment_text'][reference['start']:reference['end']],a['actor_heading'])
        with self.assertRaises(ValueError):context.build_context(unit('s2','Text đã bị thay đổi'),rows)

    def test_balanced_accuracy_penalizes_predicting_all_as_commune(self):
        self.assertEqual(balanced_accuracy(dict(tp=5,fn=0,tn=0,fp=3)),.5)

    def test_fixed_e1_loader_rejects_modified_predictions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'checkpoint').mkdir()
            hashes={'gold':'synthetic','split':'synthetic'}
            (root/'checkpoint/ai_manifest.json').write_text(json.dumps(dict(source_hashes=hashes,best_epoch=1)))
            prediction=root/'dev_predictions_epoch_1.json'
            prediction.write_text(json.dumps([dict(annotation_unit_id='u1',pred_task_present='1')]))
            (root/'completion.json').write_text(json.dumps(dict(status='complete',outputs={prediction.name:sha256(prediction)})))
            loaded,_=load_fixed_e1(root,hashes)
            self.assertEqual(loaded['u1']['pred_task_present'],'1')
            prediction.write_text('[]')
            with self.assertRaises(ValueError):load_fixed_e1(root,hashes)


if __name__=='__main__':unittest.main()
