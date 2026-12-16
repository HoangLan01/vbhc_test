"""Fixture cho bổ sung chỉ TRAIN, kế thừa nhãn cũ và cố định DEV qua nghiệm thu."""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import test_train_dev_task_proposals as fixtures
import target_field_packet as packet
import supplement_training_fields as supplement


class SupplementTests(unittest.TestCase):
    setUp=fixtures.ProposalTests.setUp
    tearDown=fixtures.ProposalTests.tearDown
    write=fixtures.ProposalTests.write
    make=fixtures.ProposalTests.make

    def parent(self):
        self.segments += [dict(document_id=doc,segment_id=key,source_location='page:2/'+key,segment_text=text)
            for doc,key,text in [
                ('train','train_extra1','Giao Phòng mẫu chủ trì lập kế hoạch công tác trước ngày 20/12/2026.'),
                ('train','train_extra2','Yêu cầu UBND xã giả định thực hiện rà soát, gửi báo cáo kết quả để tổng hợp.'),
                ('train','train_extra_duplicate','Giao Phòng mẫu chủ trì lập kế hoạch công tác trước ngày 20/12/2026.'),
                ('dev','dev_extra','Giao Phòng khác chủ trì gửi báo cáo kiểm tra trước ngày 21/12/2026.')]]
        self.write(self.root/'data/processed/candidate_segments.csv',self.segments)
        source,_=self.make()
        proposed,_=packet.build(source,root=self.root,expand_dev=0)
        parent=packet.accept(proposed,packet.core.human.io.sha256(proposed/'packet_manifest.json'),
            'SYNTHETIC_PARENT','Đã duyệt fixture cũ.','Chấp nhận gói cũ tổng hợp.',root=self.root)
        return parent

    def prepare(self):
        self.base=self.parent()
        before={p:packet.core.human.io.sha256(p) for p in self.root.rglob('*') if p.is_file()}
        folder,manifest=supplement.prepare(self.base,10,5,self.root)
        self.before=before
        return folder,manifest

    def accept(self,folder,**kwargs):
        return supplement.accept(folder,packet.core.human.io.sha256(folder/'packet_manifest.json'),
            'SYNTHETIC_NEW','Duyệt các task TRAIN mới fixture.','Chấp nhận chỉ mẫu mới tổng hợp.',root=self.root,**kwargs)

    def test_prepare_adds_only_unlabeled_TRAIN_and_preserves_parent_DEV_and_sources(self):
        folder,manifest=self.prepare()
        _,old,new,_=supplement.check(folder,self.root)
        self.assertEqual(len(new),2)
        self.assertTrue(all(row['split']=='train' and not row['reviewer_id'] for row in new))
        self.assertFalse(manifest['training_permitted'])
        self.assertEqual(manifest['summary']['old_records_requiring_review_again'],0)
        self.assertTrue(all(packet.core.human.io.sha256(p)==expected for p,expected in self.before.items()))
        combined=packet.core.human.read_json(folder/'candidates.json')
        self.assertEqual(combined[:len(old)],old)
        self.assertEqual([r for r in combined if r['split']=='dev'],[r for r in old if r['split']=='dev'])
        self.assertTrue(all(r['derived_source_segment_ids'][0] not in {'s_positive','s_negative','dev_extra'} for r in new))
        with self.assertRaises(ValueError):packet.load_approved(folder/'approved_fields_v1',self.root)
        command=(folder/'train_after_approval.txt').read_text(encoding='utf-8')
        self.assertIn(str(folder.relative_to(self.root)).replace('\\','/')+'/approved_fields_v1',command)
        report=(folder/'review.html').read_text(encoding='utf-8')
        self.assertIn('Gói TRAIN bổ sung — chỉ duyệt mẫu mới',report)
        self.assertIn(f'{len(old)} nhãn cũ đã được chấp nhận',report)

    def test_accept_reuses_old_reviews_exactly_and_loader_can_train_merged_dataset(self):
        folder,manifest=self.prepare()
        old,neg,_=packet.load_approved(self.base,self.root)
        approved=self.accept(folder)
        merged,negative,receipt=supplement.verify_merged(approved,self.root)
        self.assertEqual(merged[:len(old)],old)
        self.assertEqual(negative,neg)
        self.assertEqual(receipt['new_approved_TRAIN_records'],2)
        self.assertFalse(receipt['individual_GUI_reviews_created'])
        self.assertEqual([r for r in merged if r['split']=='dev'],[r for r in old if r['split']=='dev'])
        self.assertTrue(all(r['reviewer_id']=='SYNTHETIC_NEW' for r in merged[len(old):]))
        self.assertTrue(all(r['reviewer_id']=='SYNTHETIC_PARENT' for r in merged[:len(old)]))
        with self.assertRaises(ValueError):self.accept(folder)

    def test_review_edits_cannot_change_previous_records_or_DEV(self):
        folder,manifest=self.prepare()
        old=packet.core.human.read_json(folder/'reused_tasks_approved.json')
        decisions=self.root/'edits.json'
        decisions.write_text(json.dumps(dict(candidate_sha256=manifest['outputs']['candidates.json'],
            edits=[dict(task_id=old[-1]['task_id'],fields={'source_actor':''})])),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'Chỉ được sửa mẫu TRAIN mới'):
            self.accept(folder,decisions=decisions)
        self.assertFalse((folder/'approved_fields_v1').exists())

    def test_rejects_stale_parent_and_tampered_packet(self):
        folder,_=self.prepare()
        parent=self.base/'tasks_approved.json'
        parent.write_bytes(parent.read_bytes()+b' ')
        with self.assertRaises(ValueError):supplement.check(folder,self.root)
        self.assertFalse((folder/'approved_fields_v1').exists())

    def test_document_cap_and_dedup_are_deterministic_and_use_TRAIN_only(self):
        folder,_=self.prepare()
        _,old,new,_=supplement.check(folder,self.root)
        one=supplement.select(new,old,10,1)
        self.assertEqual(len(one),1)
        self.assertEqual(supplement.select(list(reversed(new)),old,10,1),one)
        self.assertEqual(len({supplement.text_key(r['fields']['source_text']) for r in new}),len(new))

    def test_exclude_all_new_does_not_silently_create_old_training_dataset(self):
        folder,manifest=self.prepare()
        new=packet.core.human.read_json(folder/'new_candidates.json')
        decisions=self.root/'exclude.json'
        decisions.write_text(json.dumps(dict(candidate_sha256=manifest['outputs']['candidates.json'],
            edits=[dict(task_id=r['task_id'],action='exclude') for r in new])),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'Không có mẫu mới'):
            self.accept(folder,decisions=decisions)


if __name__=='__main__':unittest.main()
