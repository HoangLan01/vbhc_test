"""Kiểm scorer tự động bằng fixture; không tạo gold/điểm nghiên cứu từ dữ liệu giả."""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import evaluate_e5_automatic as scorer

PROTOCOL=json.loads((Path(__file__).resolve().parents[1]/'config/e5_auto_evaluation_v1.json').read_text(encoding='utf-8'))


def sources(doc='D',text='alpha beta'):
    common=dict(document_id=doc,source_location='page:1/block:1',segment_text=text)
    return dict(common,segment_id='G_'+doc),dict(common,segment_id='P_'+doc)


def row(key,source,gold=True,start=0,end=None):
    end=len(source['segment_text']) if end is None else end
    ref=dict(segment_id=source['segment_id'],source_location=source['source_location'],coordinate='raw_segment_text',start=start,end=end)
    r=dict(task_id=key,document_id=source['document_id'],task_text=source['segment_text'][start:end],source_actor='',actor_role='',
        deadline_raw='',deadline_iso='',deadline_type='',deliverable='',evidence={'task_text':[ref]},commune_relevance='1')
    if gold:r.update(gold_unit='KT',routing_status='assigned',human_fields_confirmed=True,routing_human_confirmed=True)
    else:r.update(pred_unit='KT',abstain=False)
    return r


class AutoEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.gs,self.ps=sources();self.g=row('G',self.gs);self.p=row('P',self.ps,False)

    def evaluate(self,gold=None,pred=None,gs=None,ps=None,docs=None):
        return scorer.evaluate(gold or [self.g],pred if pred is not None else [self.p],gs or [self.gs],ps or [self.ps],docs or ['D'],PROTOCOL)

    def test_exact_fixture_and_distinct_raw_ids_match_by_verified_source_coordinate(self):
        m,pairs,missing,extra=self.evaluate()
        self.assertEqual(m['task_detection']['tp'],1)
        self.assertEqual(m['strict_complete_record_with_unit']['tp'],1)
        self.assertEqual(pairs[0]['source_iou'],1.)
        self.assertFalse(pairs[0]['human_reviewed']);self.assertEqual((missing,extra),([],[]))
        self.assertEqual(m['end_to_end_field_value_metrics']['source_actor']['tp'],0)

    def test_partial_span_can_pass_detection_but_cannot_earn_strict_record(self):
        p=row('P',self.ps,False,end=5)
        m,pairs,_,_=self.evaluate(pred=[p])
        self.assertEqual(pairs[0]['source_iou'],.5)
        self.assertEqual(m['task_detection']['tp'],1)
        self.assertEqual(m['strict_complete_record_with_unit']['tp'],0)

    def test_one_to_one_keeps_duplicate_outputs_as_FP_and_order_is_invariant(self):
        p2=dict(self.p,task_id='P2')
        a,pa,_,extra=self.evaluate(pred=[self.p,p2])
        b,pb,_,_=self.evaluate(pred=[p2,self.p])
        self.assertEqual(a,b);self.assertEqual(pa,pb)
        self.assertEqual(a['task_detection']['tp'],1);self.assertEqual(a['task_detection']['fp'],1)
        self.assertEqual(len(extra),1)

    def test_same_page_similar_text_with_disjoint_source_spans_never_matches(self):
        gs,ps=sources(text='alpha beta alpha beta')
        g=row('G',gs,end=10);p=row('P',ps,False,start=11)
        m,pairs,missing,extra=self.evaluate([g],[p],[gs],[ps])
        self.assertEqual(len(pairs),0)
        self.assertEqual(m['task_detection']['fn'],1);self.assertEqual(m['task_detection']['fp'],1)

    def test_negative_document_outputs_count_and_gold_outside_scope_is_not_relevant_gold(self):
        gs2,ps2=sources('NEGATIVE','other task text')
        outside=row('G0',gs2);outside['commune_relevance']='0'
        prediction=row('P0',ps2,False)
        m,_,_,extra=self.evaluate([self.g,outside],[self.p,prediction],[self.gs,gs2],[self.ps,ps2],['D','NEGATIVE'])
        self.assertEqual(m['n_gold'],1);self.assertEqual(m['n_predictions'],2)
        self.assertEqual(m['task_detection']['fp'],1);self.assertEqual(extra,['P0'])

    def test_wrong_fields_room_and_unmatched_nonempty_fields_count_as_errors(self):
        p=dict(self.p,source_actor='wrong actor',pred_unit='VP')
        m,_,_,_=self.evaluate(pred=[p])
        self.assertEqual(m['strict_complete_record_with_unit']['tp'],0)
        self.assertEqual(m['end_to_end_field_value_metrics']['source_actor']['fp'],1)
        self.assertEqual(m['end_to_end_field_value_metrics']['gold_unit']['fp'],1)
        self.assertEqual(m['end_to_end_field_value_metrics']['gold_unit']['fn'],1)
        empty,_,missing,_=self.evaluate(pred=[])
        self.assertEqual(empty['task_detection']['fn'],1);self.assertEqual(missing,['G'])

    def test_incompatible_source_coordinates_pending_labels_and_bad_spans_fail_closed(self):
        changed=dict(self.ps,segment_text='changed OCR text')
        with self.assertRaises(ValueError):self.evaluate(ps=[changed])
        bad=dict(self.g,routing_status='pending')
        with self.assertRaises(ValueError):self.evaluate(gold=[bad])
        p=copy.deepcopy(self.p);p['evidence']['task_text'][0]['end']=999
        with self.assertRaises(ValueError):self.evaluate(pred=[p])
        with self.assertRaises(ValueError):self.evaluate(pred=[self.p,self.p])


if __name__=='__main__':unittest.main()
