"""Fixture tổng hợp cho ranh giới chức năng, phối hợp và hiệu lực khi gợi ý phòng."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import task_workbench_core as core


class FunctionScopeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        source = self.root / 'SYNTHETIC_AUTHORITY.txt'
        source.write_text('Nguồn GIẢ ĐỊNH chỉ dùng kiểm thử phần mềm.', encoding='utf-8')
        def unit(key, keywords):
            return dict(unit_id=key, unit_name='Phòng giả định ' + key, keywords=keywords,
                authority_source='GIẢ ĐỊNH', source_file=source.name, source_sha256=core.io.sha256(source),
                valid_from='2026-12-01', valid_to=None)
        units = [unit('KT', ['ngân sách', 'thống kê', 'công nghệ', 'chuyển đổi số', 'an toàn thực phẩm']),
                 unit('NVTP', ['bảo hiểm xã hội', 'giáo dục pháp luật', 'vị trí việc làm']),
                 unit('HTDTMT', ['giảm nghèo', 'an toàn thực phẩm']),
                 unit('VP', ['đối ngoại', 'hợp tác quốc tế', 'khiếu nại']),
                 unit('VHXH', ['giáo dục', 'mầm non', 'y tế', 'bảo hiểm y tế', 'bảo trợ xã hội',
                               'an toàn thực phẩm', 'thông tin đối ngoại', 'phòng chống tệ nạn xã hội'])]
        self.by_id = {u['unit_id']: u for u in units}
        self.by_id['VHXH'].update(excluded_keywords=['cai nghiện ma túy', 'quản lý sau cai nghiện ma túy'],
            exclusion_source='Nguồn fixture loại trừ hai việc này.',
            keyword_suppressions=[dict(when_any=['giáo dục pháp luật'], suppress_keywords=['giáo dục'], source_basis='Fixture tư pháp.')],
            function_groups=[dict(group_id='education', title='Giáo dục giả định', keywords=['giáo dục','mầm non'],
                                  source_reference='Mục A fixture', source_pages=[2])])
        self.by_id['VP']['keyword_suppressions'] = [dict(when_any=['thông tin đối ngoại'], suppress_keywords=['đối ngoại'], source_basis='Fixture thông tin khác hợp tác quốc tế.')]
        self.by_id['KT']['keyword_suppressions'] = [dict(when_any=['giáo dục','y tế'], suppress_keywords=['thống kê','chuyển đổi số','công nghệ'], source_basis='Fixture thống kê/chuyển đổi số theo ngành.')]
        self.by_id['KT']['excluded_keywords'] = ['an toàn thông tin']
        self.config = dict(confirmed=True, catalog_complete=True, confirmed_by='SYNTHETIC_R', units=units,
            routing_method='SYNTHETIC_SCOPED_ROUTING_NOT_RESEARCH_RESULT',
            routing_subject_ignored_phrases=['giáo dục pháp luật'],
            routing_review_rules=[
                dict(rule_id='education_finance', unit_ids=['KT','VHXH'], when_any=['giáo dục','mầm non'],
                     context_any=['ngân sách'], source_basis='Fixture phối hợp.', review_note='Người duyệt chọn vai trò.'),
                dict(rule_id='food_safety', unit_ids=['KT','HTDTMT','VHXH'], when_any=['an toàn thực phẩm'],
                     context_any=[], source_basis='Fixture nhiều lĩnh vực.', review_note='Kiểm tra đối tượng/sản phẩm.'),
                dict(rule_id='sector_legal', unit_ids=['NVTP','VHXH'], when_any=['giáo dục','y tế'],
                     context_any=['giáo dục pháp luật'], source_basis='Fixture pháp luật ngành.', review_note='Rà phần việc chuyên môn.')])
        core.validate_config(self.config, self.root)

    def tearDown(self):
        self.temp.cleanup()

    def route(self, text, config=None, as_of='2026-12-15', actor=''):
        return core.route(dict(fields=dict(task_text=text, source_actor=actor)), config or self.config, 'SYNTHETIC_HASH', as_of)

    def test_distinguishes_health_insurance_social_insurance_and_poverty(self):
        for text, expected in [('Rà soát đối tượng bảo hiểm y tế.', 'VHXH'),
                               ('Triển khai bảo hiểm xã hội.', 'NVTP'),
                               ('Lập kế hoạch giảm nghèo.', 'HTDTMT')]:
            self.assertEqual(self.route(text)['proposed_unit'], expected)

    def test_legal_education_is_not_school_education_and_not_fake_sector_context(self):
        result = self.route('Tổ chức phổ biến, giáo dục pháp luật.')
        self.assertEqual(result['proposed_unit'], 'NVTP')
        self.assertNotIn('VHXH', [u['unit_id'] for u in result['candidates']])
        self.assertEqual(result['review_triggers'], [])
        self.assertTrue(self.route('Phổ biến giáo dục pháp luật về y tế.')['abstain'])

    def test_foreign_information_is_not_general_foreign_affairs(self):
        self.assertEqual(self.route('Tổ chức thông tin đối ngoại.')['proposed_unit'], 'VHXH')
        self.assertEqual(self.route('Triển khai hợp tác quốc tế.')['proposed_unit'], 'VP')

    def test_explicit_exclusion_abstains_without_guessing_another_unit(self):
        result = self.route('Triển khai phòng chống tệ nạn xã hội và cai nghiện ma túy.')
        self.assertTrue(result['abstain'])
        self.assertEqual(result['proposed_unit'], '')
        self.assertNotIn('VHXH', [u['unit_id'] for u in result['candidates']])
        self.assertEqual(result['excluded_candidates'][0]['unit_id'], 'VHXH')
        self.assertEqual(result['reason'], 'documented_scope_exclusion_requires_review')

    def test_shared_budget_and_food_topics_require_review_despite_unequal_scores(self):
        for text in ['Phân bổ ngân sách cho giáo dục mầm non.', 'Kiểm tra an toàn thực phẩm.']:
            result = self.route(text)
            self.assertTrue(result['abstain'])
            self.assertEqual(result['reason'], 'shared_function_requires_review')
            self.assertEqual(result['proposed_unit'], '')
            self.assertTrue(result['review_triggers'])

    def test_sector_statistics_do_not_default_to_economic_unit(self):
        result = self.route('Cập nhật thống kê y tế và cơ sở dữ liệu y tế.')
        self.assertEqual(result['proposed_unit'], 'VHXH')
        self.assertNotIn('KT', [u['unit_id'] for u in result['candidates']])

    def test_draft_unknown_date_and_pre_effective_period_never_auto_assign(self):
        draft = copy.deepcopy(self.config)
        draft['confirmed'] = False
        result = self.route('Triển khai bảo hiểm y tế.', draft)
        self.assertTrue(result['preview_only'])
        self.assertEqual(result['proposed_unit'], '')
        self.assertTrue(self.route('Triển khai bảo hiểm y tế.', as_of='')['abstain'])
        self.assertNotIn('VHXH', [u['unit_id'] for u in self.route('Triển khai bảo hiểm y tế.', as_of='2026-11-30')['candidates']])

    def test_candidate_evidence_and_mentioned_actor_are_independent(self):
        result = self.route('Kiểm tra giáo dục mầm non.', actor='Phòng Kinh tế')
        self.assertEqual(result['proposed_unit'], 'VHXH')
        evidence = result['candidates'][0]['matched_function_groups'][0]
        self.assertEqual(evidence['source_reference'], 'Mục A fixture')
        self.assertEqual(evidence['source_pages'], [2])

    def test_invalid_dates_suppression_and_dangling_rules_fail_validation(self):
        for mutate in [lambda c:c['units'][-1].update(valid_from='2026-02-30'),
                       lambda c:c['units'][-1]['keyword_suppressions'][0].update(suppress_keywords=['không khai báo']),
                       lambda c:c['units'][-1]['function_groups'][0].update(source_pages=[0]),
                       lambda c:c['routing_review_rules'][0].update(unit_ids=['UNKNOWN'])]:
            cfg = copy.deepcopy(self.config)
            mutate(cfg)
            with self.assertRaises(ValueError):
                core.validate_config(cfg, self.root)


if __name__ == '__main__':
    unittest.main()
