"""Kiểm thử lõi tool chốt metadata bằng file tổng hợp, không sửa lô thật."""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import review_holdout_metadata as tool


class MetadataToolTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.batch=self.root/'data/annotations/research_refresh/synthetic'
        self.batch.mkdir(parents=True)
        self.path=self.batch/'holdout_metadata_gui_recovered.csv'
        self.rows=[];reserved=[]
        for i in range(2):
            source=self.root/f'data/raw/synthetic_{i}.txt';source.parent.mkdir(parents=True,exist_ok=True)
            source.write_text('SYNTHETIC ONLY - Ngày 20/12/2026.',encoding='utf-8')
            row=dict.fromkeys(tool.io.REVIEW_COLUMNS,'')
            row.update(document_id=f'd{i}',filename=str(source.relative_to(self.root)),file_sha256=tool.io.sha256(source),
                family_id=f'f{i}',source_url_or_archive='Synthetic archive',permission_basis='Synthetic test policy',
                access_level='internal',anonymized='yes',doc_type='test',date_suggestion='2026-12-20',
                review_status='needs_review',research_status='SYNTHETIC_METADATA_NOT_GOLD')
            self.rows.append(row);reserved.append(dict(document_id=row['document_id'],file_sha256=row['file_sha256']))
        self.write_rows(self.rows)
        self.reservation=self.root/'data/splits/research_refresh_holdout_reservation.json'
        self.reservation.parent.mkdir(parents=True)
        self.reservation.write_text(json.dumps(dict(reserved_documents=reserved)))
        self.session=tool.HoldoutSession(self.path,self.root)

    def write_rows(self,rows):
        with self.path.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=tool.io.REVIEW_COLUMNS);w.writeheader();w.writerows(rows)

    def tearDown(self):self.session.close();self.temp.cleanup()

    def test_date_formats_and_calendar_validation(self):
        self.assertEqual(tool.normalize_date('20/12/2026'),'2026-12-20')
        self.assertEqual(tool.normalize_date('2026-12-20'),'2026-12-20')
        for bad in ['31/02/2026','20/12','2026-13-01']:
            with self.assertRaises(ValueError):tool.normalize_date(bad)

    def test_approval_requires_actual_review_date_and_reviewer(self):
        self.session.open();before=tool.io.sha256(self.path)
        with self.assertRaises(ValueError):self.session.save(0,dict(doc_date='20/12/2026',reviewer_id='TEST_R'),True,False)
        with self.assertRaises(ValueError):self.session.save(0,dict(doc_date='',reviewer_id='TEST_R'),True,True)
        with self.assertRaises(ValueError):self.session.save(0,dict(doc_date='20/12/2026',reviewer_id=''),True,True)
        self.assertEqual(tool.io.sha256(self.path),before)
        self.assertFalse((self.batch/'metadata_tool_backups').exists())

    def test_save_preserves_shared_metadata_backs_up_each_change_and_reloads(self):
        self.session.open();before=tool.io.sha256(self.path)
        self.session.save(0,dict(doc_date='20/12/2026',reviewer_id='TEST_R'),True,True)
        self.assertEqual(self.session.rows[0]['doc_date'],'2026-12-20')
        self.assertEqual(self.session.rows[0]['review_status'],'approved')
        self.assertEqual(self.session.rows[0]['permission_basis'],'Synthetic test policy')
        self.assertEqual(self.session.rows[0]['doc_type'],'test')
        self.assertEqual(self.session.rows[1],self.rows[1])
        backup=list((self.batch/'metadata_tool_backups').glob('*.csv'))
        self.assertEqual(tool.io.sha256(backup[0]),before)
        self.session.save(1,dict(doc_date='',reviewer_id='TEST_R'),False)
        self.assertEqual(len(list((self.batch/'metadata_tool_backups').glob('*.csv'))),2)
        reloaded=tool.HoldoutSession(self.path,self.root)
        self.assertEqual(reloaded.progress()['approved'],1)
        audit=(self.batch/'metadata_tool_audit.jsonl').read_text(encoding='utf-8')
        self.assertNotIn('Synthetic test policy',audit)
        self.assertNotIn('source_url_or_archive',audit)

    def test_lock_external_edit_and_identity_changes_are_rejected(self):
        self.session.open()
        other=tool.HoldoutSession(self.path,self.root)
        with self.assertRaises(ValueError):other.open()
        with self.assertRaises(ValueError):self.session.save(0,dict(filename='other.txt'))
        self.path.write_bytes(self.path.read_bytes()+b'\n')
        with self.assertRaises(ValueError):self.session.save(0,dict(doc_date='2026-12-20'))

    def test_tampered_source_or_wrong_reservation_blocks_approval(self):
        self.session.open()
        source=self.root/self.rows[0]['filename'];source.write_text('changed')
        with self.assertRaises(ValueError):self.session.save(0,dict(doc_date='2026-12-20',reviewer_id='TEST_R'),True,True)
        with self.assertRaises(ValueError):tool.HoldoutSession(self.path,self.root)
