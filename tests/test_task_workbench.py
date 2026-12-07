"""Kiểm thử dữ liệu tổng hợp cho nhiệm vụ, provenance, phiên và routing."""
import copy
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import task_workbench_core as wb


def segment(text, key='s1'):
    return dict(document_id='d1', segment_id=key, source_location='page:1/block:1', segment_text=text)


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class ProposalTests(unittest.TestCase):
    def test_spans_dates_and_deterministic_ids(self):
        s = segment('Giao Phòng mẫu rà soát ngân sách, gửi báo cáo trước ngày 20/12/2026.')
        a = wb.propose([s]); b = wb.propose([s])
        self.assertEqual(a[0]['task_id'], b[0]['task_id'])
        self.assertEqual(a[0]['fields']['deadline_iso'], '2026-12-20')
        self.assertEqual(a[0]['fields']['source_actor'], 'Phòng mẫu')
        for field, ev in a[0]['field_evidence'].items():
            if 'start' in ev:
                self.assertEqual(a[0]['fields'][field], s['segment_text'][ev['start']:ev['end']])
        self.assertEqual(a[0]['extraction_status'], 'suggested')

    def test_titles_polysemy_and_missing_fields(self):
        self.assertEqual(wb.propose([segment('DANH SÁCH CÁC ĐƠN VỊ TRIỂN KHAI NHIỆM VỤ')]), [])
        self.assertEqual(wb.propose([segment('Sở Dân tộc và Tôn giáo, cơ quan giao thông.')]), [])
        p = wb.propose([segment('Rà soát các hồ sơ theo yêu cầu.')])[0]
        self.assertEqual(p['fields']['source_actor'], '')
        self.assertEqual(p['fields']['deadline_raw'], '')

    def test_routing_abstains_for_draft_ties_and_no_evidence(self):
        task = wb.propose([segment('Rà soát ngân sách theo yêu cầu.')])[0]
        config = dict(confirmed=False, catalog_complete=False, units=[dict(unit_id='U1',
            unit_name='Đơn vị giả định', keywords=['ngân sách'], authority_source='fixture',
            source_file='fixture', source_sha256='fixture')])
        suggestion = wb.route(task, config, 'hash')
        self.assertTrue(suggestion['preview_only'])
        self.assertTrue(suggestion['abstain'])
        self.assertEqual(suggestion['proposed_unit'], '')
        self.assertEqual(suggestion['candidates'][0]['unit_id'], 'U1')
        config.update(confirmed=True, catalog_complete=True)
        config['units'].append(dict(config['units'][0], unit_id='U2'))
        self.assertEqual(wb.route(task, config, 'hash', '2026-12-02')['reason'], 'tied_candidates')
        task['fields']['task_text'] = 'Nội dung không có từ khóa phù hợp.'
        self.assertTrue(wb.route(task, config, 'hash', '2026-12-02')['abstain'])


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        raw = self.root/'data/raw/synthetic.txt'
        raw.parent.mkdir(parents=True)
        raw.write_text('Dữ liệu tổng hợp kiểm thử.', encoding='utf-8')
        authority = self.root/'authority.txt'
        authority.write_text('Căn cứ GIẢ ĐỊNH chỉ dùng test.', encoding='utf-8')
        self.config_path = self.root/'units.json'
        self.config = dict(confirmed=False, catalog_complete=False, units=[dict(unit_id='U1',
            unit_name='Đơn vị giả định', keywords=['ngân sách'], authority_source='GIẢ ĐỊNH',
            source_file='authority.txt', source_sha256=wb.io.sha256(authority),
            valid_from=None, valid_to=None)])
        self.config_path.write_text(json.dumps(self.config), encoding='utf-8')
        docs = [dict(document_id=k, filename='data/raw/synthetic.txt', file_sha256=wb.io.sha256(raw)) for k in ['d1', 'test_doc']]
        write_csv(self.root/'data/processed/documents_manifest.csv', docs)
        write_csv(self.root/'data/splits/batch_01_unit_split.csv', [
            dict(document_id='d1', split='dev'), dict(document_id='test_doc', split='test')])
        write_csv(self.root/'data/processed/candidate_segments.csv', [segment('Rà soát ngân sách và gửi báo cáo trước ngày 20/12/2026.')])
        self.path = wb.prepare_session('d1', self.config_path, True, self.root)
        self.session = wb.Session(self.path, self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_edit_confirm_routing_and_revision_provenance(self):
        s = self.session
        t = s.active()[0]
        immutable = wb.io.sha256(self.path/'predictions.json')
        with self.assertRaises(ValueError):
            s.suggest_route(t['task_id'], '', 'R01', 'Kiểm thử')
        fields = dict(t['fields'])
        s.edit(t['task_id'], fields, ['s1'], 'R01', 'Đã kiểm tra nguồn.', confirm=True)
        s.suggest_route(t['task_id'], '', 'R01', 'Gợi ý từ cấu hình giả định.')
        s.decide_route(t['task_id'], 'U1', 'R01', 'Lựa chọn thử trong test.')
        decision = s.get(t['task_id'])['routing_decision']
        self.assertEqual(decision['action'], 'provisional')
        self.assertEqual(decision['final_unit'], '')
        s.edit(t['task_id'], fields, ['s1'], 'R01', 'Cập nhật trường.')
        self.assertIsNone(s.get(t['task_id'])['routing_decision'])
        self.assertEqual(wb.io.sha256(self.path/'predictions.json'), immutable)
        self.assertEqual(len(list((self.path/'backups').glob('*.json'))), 4)
        reloaded = wb.Session(self.path, self.root)
        self.assertEqual(reloaded.state['revision'], 4)
        self.assertNotIn('task_text', (self.path/'audit.jsonl').read_text())
        self.assertNotIn('Đã kiểm tra nguồn', (self.path/'audit.jsonl').read_text())

    def test_split_merge_delete_keep_ancestors(self):
        s = self.session
        first = s.active()[0]['task_id']
        split = s.split(first, ['Rà soát ngân sách.', 'Gửi báo cáo.'], 'R01', 'Hai nhiệm vụ riêng.')
        self.assertEqual(len(s.active()), 2)
        parent = next(t for t in s.state['tasks'] if t['task_id'] == first)
        self.assertEqual(parent['lifecycle'], 'superseded')
        merged = s.merge(split, 'Rà soát ngân sách và gửi báo cáo.', 'R01', 'Theo dõi chung.')[0]
        self.assertEqual(set(s.get(merged)['derived_from']), set(split))
        self.assertEqual(s.get(merged)['member_segment_ids'], ['s1'])
        s.delete([merged], 'R01', 'Đề xuất thử bị loại.')
        self.assertEqual(s.active(), [])
        self.assertEqual(len(s.state['tasks']), 4)

    def test_test_scope_draft_guard_invalid_sources_and_concurrent_change(self):
        with self.assertRaises(ValueError):
            wb.prepare_session('test_doc', self.config_path, True, self.root)
        with self.assertRaises(ValueError):
            wb.prepare_session('d1', self.config_path, False, self.root)
        with self.assertRaises(ValueError):
            self.session.add(['Nhiệm vụ'], ['foreign_segment'], 'R01', 'Lý do')
        stale = wb.Session(self.path, self.root)
        self.session.add(['Nhiệm vụ bổ sung.'], ['s1'], 'R01', 'Nguồn có nhiệm vụ bị bỏ sót.')
        with self.assertRaises(ValueError):
            stale.add(['Ghi đè thử.'], ['s1'], 'R01', 'Lý do')

    def test_confirmed_config_requires_complete_authority_dates(self):
        cfg = copy.deepcopy(self.config)
        cfg.update(confirmed=True, catalog_complete=True, confirmed_by='R01')
        with self.assertRaises(ValueError):
            wb.validate_config(cfg, self.root)
        cfg['units'][0]['valid_from'] = '2026-01-01'
        wb.validate_config(cfg, self.root)
        cfg['units'][0]['valid_to'] = '2025-01-01'
        with self.assertRaises(ValueError):
            wb.validate_config(cfg, self.root)

    def test_source_tamper_is_rejected(self):
        with (self.path/'source_segments.csv').open('a', encoding='utf-8') as f:
            f.write('corrupted')
        with self.assertRaises(ValueError):
            wb.Session(self.path, self.root)
