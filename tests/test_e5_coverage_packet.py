"""Fixture tổng hợp: gói pending giữ nguồn, ID/gold và không tạo xác nhận người."""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare_e5_coverage_packet as packet


class CoveragePacketTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.src=self.root/'data/annotations/synthetic';self.src.mkdir(parents=True)
        self.pdf=self.root/'data/raw/synthetic.pdf';self.pdf.parent.mkdir(parents=True)
        self.pdf.write_bytes(b'%PDF SYNTHETIC FIXTURE NOT A REAL DOCUMENT')
        self.text='Phòng mẫu gửi báo cáo trước ngày 20/12/2026. <script>fixture</script>'
        self.ref=dict(segment_id='S_NEW',start=0,end=len(self.text),coordinate='raw_segment_text',source_location='page:1/block:1')
        def csv_file(name,rows):
            p=self.src/name
            with p.open('w',encoding='utf-8-sig',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
            return p
        self.inputs={
            'documents':csv_file('documents.csv',[dict(document_id='D',filename='data/raw/synthetic.pdf',file_sha256=packet.sha(self.pdf))]),
            'segments':csv_file('segments.csv',[dict(document_id='D',segment_id='S_NEW',source_location='page:1/block:1',segment_text=self.text)]),
            'units':csv_file('units.csv',[dict(document_id='D',annotation_unit_id='U',member_segment_ids='S_NEW')]),
            'gold':csv_file('tasks_gold.csv',[dict(document_id='D',task_id='GOLD_OLD',evidence_json=json.dumps({'source_text':[]}))])}
        self.inputs['gold_manifest']=self.src/'approval_manifest.json'
        self.inputs['gold_manifest'].write_text(json.dumps(dict(approved=True,scope='E3_TASK_FIELDS_AND_E4_ROUTING',
            output_hashes={'tasks_gold.csv':packet.sha(self.inputs['gold'])})),encoding='utf-8')
        self.spec=dict(inputs={k:str(p.relative_to(self.root)) for k,p in self.inputs.items()},
            input_hashes={k:packet.sha(p) for k,p in self.inputs.items()},document_screening=[],
            proposals=[dict(document_id='D',source_refs=[self.ref],title='Đề xuất fixture',group='TEST',
                rationale='Chỉ kiểm phần mềm.',scope_suggestion='1')])
        self.spec_path=self.src/'spec.json';self.output=self.root/'data/annotations/e5_coverage_packets/test'

    def tearDown(self):self.temp.cleanup()

    def run_build(self):
        self.spec_path.write_text(json.dumps(self.spec,ensure_ascii=False),encoding='utf-8')
        return packet.build(self.spec_path,self.output,self.root)

    def test_pending_packet_roundtrips_source_and_preserves_gold_and_escapes_HTML(self):
        before={k:packet.sha(p) for k,p in self.inputs.items()}
        result=self.run_build()
        self.assertEqual(result['preserved_approved_tasks'],1)
        self.assertEqual(result['human_confirmations_created'],0)
        self.assertFalse(result['gold_modified'])
        p=json.loads((self.output/'proposals_PENDING.json').read_text(encoding='utf-8'))[0]
        self.assertEqual(p['unit_ids'],['U'])
        self.assertEqual(p['fields']['source_text'],self.text)
        self.assertFalse(p['human_confirmed']);self.assertFalse(p['field_absences_confirmed'])
        self.assertEqual(p['gold_unit'],'')
        self.assertEqual(p['fields']['deadline_iso'],'2026-12-20')
        self.assertIn('&lt;script&gt;', (self.output/'review.html').read_text(encoding='utf-8'))
        self.assertEqual(before,{k:packet.sha(p) for k,p in self.inputs.items()})
        with self.assertRaises(ValueError):self.run_build()

    def test_tampered_source_rejected_before_creating_output(self):
        self.inputs['segments'].write_text('TAMPERED',encoding='utf-8')
        with self.assertRaises(ValueError):self.run_build()
        self.assertFalse(self.output.exists())

    def test_bad_coordinate_and_duplicate_proposals_fail_without_gold_changes(self):
        self.ref['end']=len(self.text)+1
        with self.assertRaises(ValueError):self.run_build()
        self.ref['end']=len(self.text)
        self.spec['proposals']*=2
        with self.assertRaises(ValueError):self.run_build()
        self.assertFalse(self.output.exists())

    def test_overlap_with_old_gold_requires_adjudication_not_duplicate_add(self):
        with self.inputs['gold'].open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=['document_id','task_id','evidence_json']);writer.writeheader()
            writer.writerow(dict(document_id='D',task_id='GOLD_OLD',evidence_json=json.dumps({'source_text':[self.ref]})))
        approval=json.loads(self.inputs['gold_manifest'].read_text(encoding='utf-8'))
        approval['output_hashes']['tasks_gold.csv']=packet.sha(self.inputs['gold'])
        self.inputs['gold_manifest'].write_text(json.dumps(approval),encoding='utf-8')
        self.spec['input_hashes']={k:packet.sha(p) for k,p in self.inputs.items()}
        with self.assertRaises(ValueError):self.run_build()
        self.assertFalse(self.output.exists())


if __name__=='__main__':unittest.main()
