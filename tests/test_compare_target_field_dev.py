"""Đối chiếu DEV trên fixture để kiểm literal, ID và mẫu số từng trường."""
import copy
import unittest

from test_target_field_model import example
import compare_target_field_dev as comparison


class ComparisonTests(unittest.TestCase):
    def prediction(self, row):
        return dict(task_id=row['task_id'],document_id=row['document_id'],**row['fields'],evidence=row['evidence'])

    def test_perfect_fixture_metrics_and_missing_predictions_are_not_silently_counted(self):
        row=example('dev');pred=self.prediction(row)
        result=comparison.metrics([row],[pred])
        self.assertEqual(result['record_exact_count'],1)
        self.assertEqual(result['fields']['source_actor']['exact_match_nonempty'],1.)
        with self.assertRaises(ValueError):comparison.metrics([row],[])

    def test_prediction_literal_and_raw_bounds_must_match_source(self):
        row=example('dev');pred=self.prediction(row)
        segments={'SYNTHETIC_dev':dict(document_id='dev',segment_text=row['context_text'])}
        comparison.validate_prediction(row,pred,segments)
        pred=copy.deepcopy(pred);pred['source_actor']='Chữ không có trong nguồn'
        with self.assertRaises(ValueError):comparison.validate_prediction(row,pred,segments)


if __name__=='__main__':unittest.main()
