"""Fixture tổng hợp cho extractor/routing; không tạo nhãn hoặc số đo nghiên cứu."""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import task_extraction_model as e3
import task_routing_model as e4
import run_task_experiments as runs
import train_task_extractor as train
import test_task_gold_review as fixtures


class Tokenizer:
    bos_token_id = 0
    eos_token_id = 2
    unk_token_id = 3
    def encode(self, word, add_special_tokens=False):
        return [4, 5] if word.startswith('hai') else [4]


class Encoder:
    def encode(self, texts):
        return [[1., 0.] if 'nông nghiệp' in t else [0., 1.] for t in texts]


def config():
    return dict(confirmed=True, catalog_complete=True, units=[dict(unit_id=key,
        unit_name=name, keywords=[name], authority_source='Căn cứ GIẢ ĐỊNH', source_file='fixture.txt',
        source_sha256='synthetic', valid_from='2026-12-01', valid_to=None)
        for key, name in [('A', 'nông nghiệp'), ('B', 'giáo dục')]])


class ExtractionTests(unittest.TestCase):
    def test_word_segmentation_preserves_original_unicode_offsets(self):
        text = '  Cơ\tquan  tổng hợp\n báo cáo.'
        words = e3.aligned_words(text, lambda t: ['Cơ quan', 'tổng hợp', 'báo cáo', '.'])
        self.assertEqual([text[w['start']:w['end']] for w in words], ['Cơ\tquan', 'tổng hợp', 'báo cáo', '.'])
        self.assertEqual(words[0]['word'], 'Cơ_quan')
        with self.assertRaises(ValueError):
            e3.aligned_words('Văn bản gốc', lambda t: ['Văn', 'bản', 'đã sửa'])

    def test_alignment_rejects_ambiguous_occurrences(self):
        self.assertIsNone(e3.unique_span('Cơ quan A. Cơ quan A.', 'Cơ quan A'))
        self.assertEqual(e3.unique_span('Cơ\tquan A', 'Cơ quan A'), [0, 9])
        self.assertIsNone(e3.unique_span('Nguyên văn', 'Diễn giải'))

    def test_combining_unicode_and_old_tone_position_keep_raw_coordinates(self):
        text = 'Uỷ ban bưu chi\u0301nh'
        words = e3.aligned_words(text)
        self.assertEqual(text[words[-1]['start']:words[-1]['end']], 'bưu chi\u0301nh')
        span = e3.unique_span(text, 'bưu chính')
        self.assertEqual(text[span[0]:span[1]], 'bưu chi\u0301nh')
        self.assertEqual(words[0]['start'], 0)

    def test_sliding_windows_cover_tail_and_allow_task_actor_overlap(self):
        text = ' '.join(['hai_từ'] + ['abc'] * 28)
        spans = dict(task_text=[[0, len(text)]], source_actor=[[0, 6]])
        rows = e3.windows(text, Tokenizer(), 12, 2, spans, lambda t: t.split())
        self.assertGreater(len(rows), 1)
        self.assertEqual(max(p[1] for row in rows for p in row['positions'] if p), len(text))
        self.assertTrue(all(len(row['input_ids']) <= 12 for row in rows))
        self.assertEqual(rows[0]['labels'][0][:3], [-100, 1, -100])
        self.assertEqual(rows[0]['labels'][1][:3], [-100, 1, -100])
        self.assertEqual(len(rows[0]['labels'][0]), len(rows[0]['input_ids']))

    def test_unknown_field_is_masked_not_a_fabricated_negative(self):
        row = e3.windows('nguồn thử', Tokenizer(), 12, 1, {'task_text': [[0, 9]]}, lambda t: t.split())[0]
        self.assertTrue(all(tag == -100 for tag in row['labels'][1]))
        with self.assertRaises(ValueError):
            e3.windows('hai_từ', Tokenizer(), 3)

    def test_decode_does_not_merge_disjoint_fields_or_fabricate_repeated_offsets(self):
        refs = [None, (0, 2), None, (3, 5), (6, 8), (9, 11), None]
        self.assertEqual(e3.decode_runs(refs, [0, 1, 0, 2, 0, 2, 0]), [[0, 5], [9, 11]])
        self.assertEqual(e3.merge_runs([[0, 5], [3, 9], [10, 13]]), [[0, 9], [10, 13]])

    def test_span_projection_across_raw_segments(self):
        refs = [dict(segment_id='s1', start=10, end=15, coordinate='raw_segment_text'),
                dict(segment_id='s2', start=2, end=8, coordinate='raw_segment_text')]
        result = e3.project_spans(refs, {'task_text': [[3, 9]]}, {})
        self.assertEqual([(r['segment_id'], r['start'], r['end']) for r in result['task_text']],
                         [('s1', 13, 15), ('s2', 2, 5)])

    def test_baseline_deadline_does_not_invent_a_day_or_change_the_source(self):
        text = 'Gửi báo cáo trước ngày 20/12/2026.'
        fields, refs = e3.rule_fields(text)
        self.assertEqual(fields['deadline_iso'], '2026-12-20')
        for field, spans in refs.items():
            self.assertEqual(fields[field], '\n'.join(text[a:b] for a, b in spans))
        fields, _ = e3.rule_fields('Thực hiện trong quý IV/2026.')
        self.assertEqual(fields['deadline_iso'], '')

    def test_external_families_keep_identical_pairs_and_pdf_hashes_in_one_partition(self):
        docs = [dict(external_document_id=k, pdf_sha256=h) for k, h in [('d1', 'h1'), ('d2', 'h2'), ('d3', 'h2'), ('d4', 'h4')]]
        pairs = [dict(external_document_id=k, pair_sha256=h) for k, h in [('d1', 'p'), ('d2', 'p'), ('d4', 'q')]]
        families = train.external_families(docs, pairs)
        self.assertEqual(len({families[k] for k in ['d1', 'd2', 'd3']}), 1)
        self.assertNotEqual(families['d1'], families['d4'])

    def test_forward_and_backward_train_two_overlapping_bio_heads(self):
        import torch
        from unittest.mock import patch
        from transformers import RobertaConfig, RobertaModel
        tiny = RobertaModel(RobertaConfig(vocab_size=20, hidden_size=12, num_hidden_layers=2,
            num_attention_heads=2, intermediate_size=24, max_position_embeddings=32))
        with patch('transformers.AutoModel.from_pretrained', return_value=tiny):
            model = e3.create_model('SYNTHETIC', train_layers=1)
        logits = model(torch.tensor([[0, 4, 5, 2]]), torch.tensor([[1, 1, 1, 1]]))
        self.assertEqual(tuple(logits.shape), (1, 2, 4, 3))
        loss = sum(torch.nn.functional.cross_entropy(logits[:, h].reshape(-1, 3),
            torch.tensor([-100, 1, 2, -100])) for h in range(2))
        loss.backward()
        self.assertIsNotNone(model.heads[0].weight.grad)
        self.assertIsNotNone(model.heads[1].weight.grad)
        self.assertFalse(next(model.encoder.encoder.layer[0].parameters()).requires_grad)
        self.assertTrue(next(model.encoder.encoder.layer[1].parameters()).requires_grad)


class RoutingTests(unittest.TestCase):
    def test_each_task_is_routed_independently_and_effective_date_is_enforced(self):
        router = e4.Router(config(), 'SYNTHETIC', Encoder(), threshold=.1, margin=.05)
        self.assertEqual(router.predict('nông nghiệp', '2026-12-15', 'embedding')['pred_unit'], 'A')
        self.assertEqual(router.predict('giáo dục', '2026-12-15', 'embedding')['pred_unit'], 'B')
        self.assertTrue(router.predict('nông nghiệp', '2026-11-30', 'embedding')['abstain'])

    def test_hybrid_applies_documented_review_guard_without_giving_it_to_semantic_baseline(self):
        cfg = config()
        cfg['routing_review_rules'] = [dict(rule_id='SYNTHETIC', when_any=['nông nghiệp'], unit_ids=['A'],
            source_basis='Căn cứ GIẢ ĐỊNH', review_note='Cần người quyết định fixture.')]
        router = e4.Router(cfg, 'SYNTHETIC', Encoder(), threshold=.1)
        self.assertFalse(router.predict('nông nghiệp', '2026-12-15', 'embedding')['abstain'])
        self.assertTrue(router.predict('nông nghiệp', '2026-12-15', 'hybrid')['abstain'])

    def test_abstains_on_tie_and_never_silently_substitutes_a_missing_encoder(self):
        cfg = config()
        cfg['units'][1]['keywords'] = ['nông nghiệp']
        router = e4.Router(cfg, 'SYNTHETIC')
        self.assertTrue(router.predict('nông nghiệp', '2026-12-15', 'rule')['abstain'])
        with self.assertRaises(ValueError):
            router.predict('nông nghiệp', '2026-12-15', 'embedding')
        with self.assertRaises(ValueError):
            e4.cosine([float('nan')], [1.])

    def test_prediction_api_never_receives_gold_field_or_room_answers(self):
        row = dict(task_id='t1', document_id='d1', source_text='nguồn', task_text='việc',
            source_actor='ĐÁP ÁN KHÔNG ĐƯỢC ĐỌC', gold_unit='SECRET', deadline_raw='SECRET',
            routing_decision_json='SECRET', evidence_json=json.dumps({'source_text': [{'segment_id': 's1'}],
                'source_actor': ['SECRET']}))
        expected3 = runs.oracle_inputs([row], 'E3')
        expected4 = runs.oracle_inputs([row], 'E4')
        row.update(source_actor='THAY ĐỔI', gold_unit='KHÁC', deadline_raw='KHÁC')
        self.assertEqual(expected3, runs.oracle_inputs([row], 'E3'))
        self.assertEqual(expected4, runs.oracle_inputs([row], 'E4'))
        self.assertNotIn('SECRET', json.dumps(expected3+expected4))


class PipelineTests(unittest.TestCase):
    setUp = fixtures.TaskGoldTests.setUp
    tearDown = fixtures.TaskGoldTests.tearDown
    review = fixtures.TaskGoldTests.review

    def test_synthetic_oracle_run_writes_verifiable_predictions_and_refuses_overwrite_or_tamper(self):
        from unittest.mock import patch
        self.review()
        gold = self.session.export(True, 'SYNTHETIC_R', 'Nghiệm thu fixture.')
        config_path = self.root/'config/units.json'
        lock = self.root/'synthetic_lock.json'
        fixture_config = dict(E3_methods=['rule'], E4_methods=['rule'], routing_as_of='2026-12-15',
            similarity_threshold=.35, similarity_margin=.05, hybrid_alpha=.75,
            parameter_origin='SYNTHETIC_ONLY', E3_input_fields=['source_text'], E4_input_fields=['task_text'])
        fixture_lock = dict(configuration=fixture_config, source_hashes={str(config_path.relative_to(self.root)):
            runs.gold_core.human.io.sha256(config_path)})
        lock.write_text(json.dumps(fixture_lock), encoding='utf-8')
        actual_loader = runs.evaluation.load_gold
        with patch.object(runs, 'ROOT', self.root), patch.object(runs.evaluation, 'load_gold',
                side_effect=lambda p: actual_loader(p, self.root)):
            for experiment in ['E3', 'E4']:
                out = self.root/'results'/experiment
                manifest = runs.predict(lock, gold, experiment, 'rule', out)
                self.assertEqual(manifest['prediction_scope'], runs.SCOPE[experiment])
                self.assertFalse(manifest['gold_answer_fields_used'])
                self.assertEqual(manifest['predictions_sha256'], runs.gold_core.human.io.sha256(out/'predictions.json'))
                self.assertEqual(manifest['log_sha256'], runs.gold_core.human.io.sha256(out/'inference.jsonl'))
                runs.check_hashes(manifest['source_hashes'])
                with self.assertRaisesRegex(ValueError, 'Không ghi đè'):
                    runs.predict(lock, gold, experiment, 'rule', out)
            config_path.write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'khác cấu hình đã khóa'):
                runs.predict(lock, gold, 'E3', 'rule', self.root/'results/tampered')


if __name__ == '__main__':
    unittest.main()
