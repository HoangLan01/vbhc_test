"""Fixture kiểm tra E3 oracle, E4 abstention và E5 đủ FP/FN, không là metric thật."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import evaluate_task_gold as tool


def gold_task(key='g1', unit='U1'):
    return dict(task_id=key,document_id='d1',task_text='Làm việc tổng hợp.',source_actor='Cơ quan giả định',
        actor_role='chủ trì',deadline_raw='',deadline_iso='',deadline_type='',deliverable='',
        commune_relevance='1',gold_unit=unit,routing_status='assigned',
        evidence={'source_actor':[dict(segment_id='s1',start=0,end=4,coordinate='raw_segment_text')]})


def pair(g='g1',p='p1',**overrides):
    row=dict(gold_task_id=g,pred_task_id=p,reviewer_id='SYNTHETIC_R',rationale='Đã so cặp fixture.',
             **{k:'1' for k in tool.MATCH_FIELDS})
    row.update(overrides)
    return row


class TaskEvaluationTests(unittest.TestCase):
    def test_product_qc_uses_requested_noun_phrase_not_reference_document(self):
        self.assertIsNone(tool.review.explicit_product_in_quote('Căn cứ Báo cáo số 1 về hồ sơ và tài liệu.'))
        text='Chuẩn bị đầy đủ báo cáo, hồ sơ, tài liệu có liên quan để phục vụ buổi làm việc.'
        p=tool.review.explicit_product_in_quote(text)
        self.assertEqual(p['value'],'báo cáo, hồ sơ, tài liệu có liên quan')
        self.assertEqual(text[p['start']:p['end']],p['value'])
        p=tool.review.explicit_product_in_quote('Xây dựng lịch hoạt động định kỳ, tăng hoạt động cuối tuần.')
        self.assertEqual(p['value'],'lịch hoạt động định kỳ')

    def test_actor_qc_marks_syntactic_occurrence_instead_of_guessing_a_repeated_phrase(self):
        text='Các cơ sở giáo dục công lập có trách nhiệm báo cáo. Các cơ sở giáo dục công lập phối hợp.'
        proposal=tool.review.explicit_actor_in_quote(text,True)
        self.assertEqual(proposal['start'],0)
        self.assertEqual(text[proposal['start']:proposal['end']],'Các cơ sở giáo dục công lập')

    def test_deadline_iso_cannot_invent_day_from_same_year_or_date_range(self):
        tool.review.validate_deadline(dict(deadline_raw='trước ngày 20/12/2026',deadline_iso='2026-12-20'))
        for raw,iso in [('trước ngày 20/12/2026','2026-12-21'),('trong tháng 12/2026','2026-12-20'),
                        ('từ 01/12/2026 đến 20/12/2026','2026-12-20')]:
            with self.assertRaises(ValueError):tool.review.validate_deadline(dict(deadline_raw=raw,deadline_iso=iso))

    def test_e3_missing_prediction_never_earns_credit_for_blank_gold_fields(self):
        result=tool.evaluate_e3([gold_task()],[])
        self.assertEqual(result['record_exact_match'],0)
        self.assertEqual(result['fields']['deliverable']['value_exact_match'],0)
        self.assertIsNone(result['fields']['deliverable']['value_exact_match_nonempty'])

    def test_e3_value_and_character_span_are_separate_and_oracle_named(self):
        g=gold_task();p=copy.deepcopy(g)
        p['evidence']['source_actor'][0].update(start=2,end=6)
        result=tool.evaluate_e3([g],[p])
        self.assertEqual(result['fields']['source_actor']['value_exact_match'],1)
        self.assertEqual(result['fields']['source_actor']['character_span_micro']['f1'],0.5)
        self.assertIn('ORACLE',result['scope'])
        with self.assertRaises(ValueError):tool.evaluate_e3([g],[dict(p,task_id='unknown')])

    def test_e4_counts_model_abstention_and_does_not_invent_gold_for_unknown_room(self):
        gold=[gold_task(),gold_task('g2','U2'),dict(gold_task('g3',''),routing_status='abstain')]
        predictions=[dict(task_id='g1',document_id='d1',pred_unit='U1',candidates=['U1','U2']),
                     dict(task_id='g2',document_id='d1',pred_unit='',candidates=[],abstain=True)]
        r=tool.evaluate_e4(gold,predictions,{'U1','U2'})
        self.assertEqual(r['n_assigned_gold'],2)
        self.assertEqual(r['gold_abstentions'],1)
        self.assertEqual(r['top1'],0.5)
        self.assertEqual(r['coverage'],0.5)
        self.assertEqual(r['prediction_abstentions'],1)

    def test_e5_extra_prediction_is_false_positive_and_missing_gold_is_false_negative(self):
        gold=[gold_task(),gold_task('g2')]
        predictions=[dict(task_id='p1',document_id='d1',pred_unit='U1'),dict(task_id='p_extra',document_id='d1')]
        matches=[pair(),pair(g='g2',p=''),pair(g='',p='p_extra')]
        r=tool.evaluate_e5(gold,predictions,matches,['d1'])
        self.assertEqual(r['task_detection']['tp'],1)
        self.assertEqual(r['task_detection']['fp'],1)
        self.assertEqual(r['task_detection']['fn'],1)
        self.assertEqual(r['task_detection']['f1'],0.5)

    def test_e5_wrong_field_is_not_complete_record_even_when_task_matched(self):
        r=tool.evaluate_e5([gold_task()],[dict(task_id='p1',document_id='d1',pred_unit='U1')],[pair(actor_correct='0')],['d1'])
        self.assertEqual(r['task_detection']['f1'],1)
        self.assertEqual(r['complete_record_with_unit']['f1'],0)
        self.assertEqual(r['complete_record_with_unit']['fp'],1)
        self.assertEqual(r['complete_record_with_unit']['fn'],1)

    def test_e5_does_not_omit_extra_output_or_reuse_pred_for_two_gold_tasks(self):
        g=[gold_task(),gold_task('g2')];p=[dict(task_id='p1',document_id='d1',pred_unit='U1'),dict(task_id='p2',document_id='d1',pred_unit='U1')]
        with self.assertRaises(ValueError):tool.evaluate_e5(g,p,[pair(),pair(g='g2',p='')],['d1'])
        with self.assertRaises(ValueError):tool.evaluate_e5(g,p,[pair(),pair(g='g2',p='p1'),pair(g='',p='p2')],['d1'])

    def test_e5_blocks_unreviewed_negative_document_and_cross_document_pair(self):
        g=[gold_task()];p=[dict(task_id='p1',document_id='d1')]
        with self.assertRaises(ValueError):tool.evaluate_e5(g,p,[pair()],['d1'],['d1','d_negative'])
        with self.assertRaises(ValueError):tool.evaluate_e5(g,[dict(task_id='p1',document_id='d2')],[pair()],['d1','d2'])

    def test_e5_cannot_mark_wrong_room_as_correct(self):
        with self.assertRaisesRegex(ValueError,'unit_correct'):
            tool.evaluate_e5([gold_task()],[dict(task_id='p1',document_id='d1',pred_unit='U2')],[pair()],['d1'])


if __name__=='__main__':unittest.main()
