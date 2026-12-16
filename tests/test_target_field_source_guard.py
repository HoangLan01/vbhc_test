"""Fixture cho ràng buộc cú pháp nguồn và bỏ mention sản phẩm không được giao."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from target_field_source_guard import guarded_decode


class GuardTests(unittest.TestCase):
    def item(self,text):
        return dict(task_id='SYNTHETIC',document_id='d',source_text=text,
            source_refs=[dict(segment_id='s',start=0,end=len(text),coordinate='raw_segment_text',source_location='fixture:1')])

    def test_explicit_source_syntax_preserves_full_actor_and_requested_product(self):
        text='Giao Phòng giả định chủ trì gửi báo cáo kết quả trước ngày 20/12/2026.'
        result=guarded_decode(self.item(text),dict(evidence={}))
        self.assertEqual(result['source_actor'],'Phòng giả định')
        self.assertEqual(result['deliverable'],'báo cáo kết quả')
        self.assertEqual(result['deadline_iso'],'2026-12-20')
        self.assertEqual(result['actor_role'],'chủ trì')
        for field,refs in result['evidence'].items():
            self.assertEqual(result[field],'\n'.join(text[r['start']:r['end']] for r in refs))

    def test_reference_report_is_not_requested_product_and_iso_is_not_invented(self):
        item=self.item('Căn cứ Báo cáo số 1, thực hiện rà soát.')
        result=guarded_decode(item,dict(deliverable='Báo cáo',evidence={}))
        self.assertEqual(result['deliverable'],'')
        self.assertEqual(result['deadline_iso'],'')


if __name__=='__main__':unittest.main()
