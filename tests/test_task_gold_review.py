"""Fixture tổng hợp cho review task/phòng nguyên tử, provenance và phiên bản gold."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import task_gold_core as tool
import holdout_adjudication_core as adjudication
import prepare_holdout_review_packet as packets
from test_holdout_adjudication import completed_fixture


def fixture(root):
    batch, _ = completed_fixture(root)
    source = adjudication.Session(adjudication.initialize(batch, root), root=root)
    packet = source.path / 'review_packets/SYNTHETIC_PACKET'
    packets.build(source, dict(source_state_sha256=source.expected_hash, proposals=[dict(
        unit_id='u_heldout', selected_side='A', rationale='Căn cứ fixture.', flags=[])]), packet)
    packets.accept_unit_labels(source, packet, 'SYNTHETIC_R', 'Đồng ý nhãn unit fixture.')
    authority = root / 'authority.txt'
    authority.write_text('Căn cứ GIẢ ĐỊNH chỉ dùng test.', encoding='utf-8')
    config = root / 'config/units.json'
    config.parent.mkdir()
    tool.human.write_json(config, dict(confirmed=True, catalog_complete=True, confirmed_by='SYNTHETIC_R', units=[dict(
        unit_id='U1', unit_name='Phòng giả định', keywords=['nhiệm vụ', 'tổng hợp'], authority_source='GIẢ ĐỊNH mục 1',
        source_file='authority.txt', source_sha256=tool.human.io.sha256(authority), valid_from='2026-12-01', valid_to=None)]))
    return batch, packet, config


class TaskGoldTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.batch, self.packet, self.config = fixture(self.root)
        self.before = {p:tool.human.io.sha256(p) for p in self.root.rglob('*') if p.is_file()}
        self.path = tool.initialize(self.batch, self.root, self.packet, self.config)
        self.session = tool.Session(self.path, root=self.root)
        self.session.open()
        self.key = self.session.tasks()[0]['task_id']

    def tearDown(self):
        self.session.close()
        self.temp.cleanup()

    def review(self, key=None, **kwargs):
        task = next(t for t in self.session.tasks() if t['task_id']==(key or self.key))
        params = dict(checked=True, mode='assigned', unit='U1', as_of='2026-12-15',
                      evidence_unit='Mục 1 của căn cứ GIẢ ĐỊNH.', inventory_complete=True)
        params.update(kwargs)
        return self.session.review_and_route(task['unit_id'], task['fields'], task['anchor_segment_ids'],
            'SYNTHETIC_ADJ', 'Đã rà nguồn và phần việc fixture.', task['task_id'], task['evidence'], **params)

    def test_initialization_preserves_ids_and_requires_new_routing_review(self):
        candidate = tool.human.io.read_csv_rows(self.packet/'tasks_candidate.csv', True)[1][0]
        self.assertEqual(self.key, candidate['task_id'])
        self.assertEqual(self.session.progress()['pending_tasks'], 1)
        self.assertEqual(self.session.state['routing_reviews'], {})
        self.assertTrue(all(tool.human.io.sha256(p)==h for p,h in self.before.items()))
        self.assertEqual(tool.initialize(self.batch,self.root,self.packet,self.config), self.path)

    def test_combined_review_is_one_commit_and_records_absences_separately(self):
        self.review()
        self.assertEqual(self.session.state['revision'], 1)
        self.assertEqual(self.session.progress()['pending_tasks'], 0)
        review = self.session.state['field_reviews'][self.key]
        self.assertEqual(review['field_presence']['source_actor'], 'not_stated_after_source_review')
        self.assertEqual(self.session.state['routing_reviews'][self.key]['gold_unit'], 'U1')
        self.assertEqual(self.session.progress()['units_completed'], 2)

    def test_exact_duplicates_block_freeze_and_user_consolidation_preserves_canonical_review(self):
        self.review()
        first=self.session.tasks()[0]
        other=self.session.review_and_route(first['unit_id'],first['fields'],first['anchor_segment_ids'],
            'SYNTHETIC_ADJ','Thêm bản trùng fixture.',evidence_overrides=first['evidence'],checked=True,
            mode='assigned',unit='U1',as_of='2026-12-15',evidence_unit='Mục 1 của căn cứ GIẢ ĐỊNH.',inventory_complete=True)
        self.assertEqual(len(self.session.duplicate_groups()),1)
        with self.assertRaises(ValueError):self.session.export(True,'SYNTHETIC_ADJ','Chưa gộp trùng.')
        aliases=self.session.consolidate_exact_duplicates('SYNTHETIC_ADJ','Gộp bản trùng theo nguồn fixture.')
        self.assertEqual(aliases[0]['alias_task_id'],other)
        self.assertEqual(aliases[0]['canonical_task_id'],self.key)
        self.assertEqual(self.session.tasks()[0]['task_id'],self.key)
        self.assertEqual(self.session.progress()['pending_tasks'],0)
        self.assertEqual(self.session.progress()['quality_issues'],0)
        self.assertEqual(next(t for t in self.session.state['tasks']['A'] if t['task_id']==other)['lifecycle'],'duplicate_alias')
        self.session.export(True,'SYNTHETIC_ADJ','Đã kiểm tra và gộp đúng fixture.')

    def test_invalid_date_unit_or_unchecked_review_is_atomic_no_partial_save(self):
        before = self.session.expected_hash
        for params in [dict(checked=False),dict(unit='UNKNOWN'),dict(as_of='2026-11-30'),dict(evidence_unit='')]:
            with self.assertRaises(ValueError):self.review(**params)
            self.assertEqual(self.session.expected_hash,before)
            self.assertEqual(self.session.state['revision'],0)
        self.assertFalse((self.path/'backups').exists())

    def test_abstention_is_reviewed_without_fabricating_gold_unit(self):
        self.review(mode='abstain',unit='',evidence_unit='')
        route=self.session.state['routing_reviews'][self.key]
        self.assertEqual(route['gold_unit'],'')
        self.assertEqual(route['mode'],'abstain')
        self.assertEqual(self.session.progress()['pending_tasks'],0)

    def test_edit_invalidates_field_route_inventory_and_document_coverage(self):
        self.review()
        self.session.mark_document('heldout','SYNTHETIC_ADJ','Đã rà nguồn fixture.')
        task=self.session.tasks()[0]
        self.session.save_task(task['unit_id'],dict(task['fields'],task_text='Diễn đạt lại theo nguồn fixture.'),
            task['anchor_segment_ids'],'SYNTHETIC_ADJ','Sửa trường.',task['task_id'],task['evidence'])
        self.assertEqual(self.session.progress()['pending_tasks'],1)
        self.assertEqual(self.session.progress()['documents_checked'],0)
        self.assertNotIn(self.key,self.session.state['routing_reviews'])

    def test_freeze_requires_review_and_never_changes_source_unit_gold(self):
        with self.assertRaises(ValueError):self.session.export(True,'R','Chưa rà.')
        self.review()
        folder=self.session.export(True,'SYNTHETIC_ADJ','Nghiệm thu gold fixture.')
        manifest=tool.human.read_json(folder/'approval_manifest.json')
        self.assertTrue(manifest['approved'])
        self.assertFalse(manifest['E5_document_coverage_complete'])
        self.assertTrue(all(tool.human.io.sha256(folder/n)==h for n,h in manifest['output_hashes'].items()))
        import evaluate_task_gold as evaluation
        loaded,loaded_manifest,catalog=evaluation.load_gold(folder,self.root)
        self.assertEqual(loaded[0]['gold_unit'],'U1')
        self.assertTrue(loaded_manifest['approved'])
        self.assertTrue(all(tool.human.io.sha256(p)==h for p,h in self.before.items()))

    def test_cross_unit_merge_keeps_parent_ids_and_source_mapping(self):
        unit=self.session.unit('u_h2')
        fields=dict.fromkeys(tool.human.FIELDS,'')
        fields.update(source_text=unit['unit_text'],task_text=unit['unit_text'],commune_relevance='1')
        second=self.session.save_task('u_h2',fields,['s_h2'],'R','Thêm task tổng hợp.')
        with self.assertRaises(ValueError):self.session.merge_across_units([self.key,second],'R','Không ghép khác tài liệu.')
        first=self.session.tasks()[0]
        fields=copy.deepcopy(first['fields'])
        extra=self.session.save_task(first['unit_id'],fields,first['anchor_segment_ids'],'R','Task thứ hai tổng hợp.')
        child=self.session.merge_across_units([self.key,extra],'R','Ghép hai task cùng nguồn.')
        task=next(t for t in self.session.tasks() if t['task_id']==child)
        self.assertEqual(set(task['derived_from']),{self.key,extra})
        self.assertEqual(task['label_status'],'draft')
        self.assertTrue(task['evidence']['source_text'])
        self.assertTrue(all(t['lifecycle']=='superseded' for t in self.session.state['tasks']['A'] if t['task_id'] in {self.key,extra}))

    def test_actual_two_source_units_merge_and_review_as_one_task(self):
        # Phiên tối thiểu tổng hợp với hai block trong cùng file; không thay
        # metadata của fixture khác để giả vờ hai tài liệu là một.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'data/annotations/research_refresh/synthetic/holdout_labels_v1'/tool.FOLDER
            path.mkdir(parents=True)
            authority=root/'authority.txt';authority.write_bytes((self.root/'authority.txt').read_bytes())
            raw=root/'source.txt';texts=['Yêu cầu lập hồ sơ tổng hợp.','Gửi kết quả cho cơ quan theo dõi.']
            raw.write_text('\n'.join(texts),encoding='utf-8')
            segments=[];units=[];tasks=[];structure={}
            for index,text in enumerate(texts,1):
                u,s=f'u{index}',f's{index}';loc=f'page:1/block:{index}'
                segments.append(dict(document_id='d',segment_id=s,source_location=loc,segment_text=text))
                units.append(dict(annotation_unit_id=u,document_id='d',source_locations=loc,member_segment_ids=s,unit_text=text,
                                  task_present='1',commune_relevance='1'))
                structure[u]=dict(unit_id=u,lifecycle='active',parents=[],ranges=[dict(source_unit_id=u,start=0,end=len(text))])
                fields=dict.fromkeys(tool.human.FIELDS,'');fields.update(source_text=text,task_text=text,commune_relevance='1')
                refs=[dict(segment_id=s,start=0,end=len(text),source_location=loc,coordinate='raw_segment_text')]
                tasks.append(dict(task_id=f't{index}',unit_id=u,related_unit_ids=[u],document_id='d',lifecycle='active',derived_from=[],
                    fields=fields,evidence={'source_text':refs,'task_text':copy.deepcopy(refs)},anchor_segment_ids=[s],label_status='draft',reviewer_id='',rationale=''))
            docs=[dict(document_id='d',filename='source.txt',file_sha256=tool.human.io.sha256(raw))]
            for name,rows in [('source_units.csv',units),('source_segments.csv',segments),('source_documents.csv',docs),('approved_units_snapshot.csv',units)]:
                tool.human.io.write_csv_atomic(path/name,list(rows[0]),rows)
            tool.human.write_json(path/'units_config.json',self.session.config)
            state=dict(revision=0,units=structure,qc={},labels={'A':{},'B':{}},tasks={'A':tasks,'B':[]},
                document_checks={'A':{},'B':{}},field_reviews={},routing_reviews={},default_routing_as_of='2026-12-15')
            tool.human.write_json(path/'state.json',state)
            tool.human.write_json(path/'manifest.json',dict(source_bindings={'source.txt':tool.human.io.sha256(raw),'authority.txt':tool.human.io.sha256(authority)},
                immutable_hashes={n:tool.human.io.sha256(path/n) for n in ['source_units.csv','source_segments.csv','source_documents.csv','approved_units_snapshot.csv','units_config.json']},
                initial_state_sha256=tool.human.io.sha256(path/'state.json')))
            s=tool.Session(path,root=root);s.open()
            try:
                child=s.merge_across_units(['t1','t2'],'SYNTHETIC_ADJ','Hai block của cùng đầu việc fixture.')
                t=s.tasks()[0];self.assertEqual(t['task_id'],child);self.assertEqual(t['related_unit_ids'],['u1','u2'])
                s.review_and_route(t['unit_id'],t['fields'],t['anchor_segment_ids'],'SYNTHETIC_ADJ','Đã rà nguồn hai block.',child,t['evidence'],
                    checked=True,unit='U1',mode='assigned',as_of='2026-12-15',evidence_unit='Căn cứ fixture.',inventory_complete=True)
                self.assertEqual(s.progress()['units_completed'],2)
                self.assertEqual(len(s.tasks()),1)
                export=s.export(True,'SYNTHETIC_ADJ','Nghiệm thu một task từ hai block.')
                mapping=tool.human.io.read_csv_rows(export/'task_unit_mapping.csv',True)[1]
                self.assertEqual({r['annotation_unit_id'] for r in mapping},{'u1','u2'})
            finally:s.close()


if __name__=='__main__':unittest.main()
