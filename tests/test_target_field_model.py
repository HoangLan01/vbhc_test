"""Kiểm thử model/gate trên dữ liệu tổng hợp; không tạo metric hoặc gold thật."""
import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import target_field_model as model
import finetune_target_fields as training
import task_extraction_model as source


class Tokenizer:
    bos_token_id, eos_token_id, pad_token_id, unk_token_id = 0, 2, 1, 3
    def encode(self, word, add_special_tokens=False):
        return [4, 5] if len(word) > 5 else [4]


def example(split='train'):
    text = 'Phòng giả định chủ trì gửi báo cáo trước ngày 20/12/2026.'
    fields = dict(source_text=text, task_text=text, source_actor='Phòng giả định', actor_role='chủ trì',
        deadline_raw='trước ngày 20/12/2026', deadline_iso='2026-12-20', deadline_type='trước ngày',
        deliverable='báo cáo', commune_relevance='1')
    refs = {}
    for field in ['source_text','task_text','source_actor','deadline_raw','deliverable']:
        start = text.index(fields[field])
        refs[field] = [dict(segment_id='SYNTHETIC_'+split, start=start, end=start+len(fields[field]),
                       coordinate='raw_segment_text', source_location='synthetic:1')]
    return dict(task_id='SYNTHETIC_'+split, document_id=split, split=split,
        context_text=text, context_refs=refs['source_text'], fields=fields, evidence=refs)


class TargetModelTests(unittest.TestCase):
    def test_new_heads_resume_exact_actor_weights_and_all_losses_backpropagate(self):
        import torch
        from transformers import RobertaConfig, RobertaModel
        torch.set_num_threads(2)
        tiny = RobertaModel(RobertaConfig(vocab_size=20, hidden_size=12, num_hidden_layers=2,
            num_attention_heads=2, intermediate_size=24, max_position_embeddings=96))
        with patch('transformers.AutoModel.from_pretrained', return_value=tiny):
            old = source.create_model('SYNTHETIC', 1)
            initial = copy.deepcopy(old.state_dict())
            target = model.create_model('SYNTHETIC', 1, initial)
        self.assertTrue(torch.equal(target.heads[1].weight, initial['heads.1.weight']))
        self.assertEqual(len(target.heads), 4)
        self.assertEqual(target.focus_embedding.weight.abs().sum().item(), 0)
        encoded = model.encode(example(), Tokenizer(), 48, 8)
        x, labels, presence, roles = model.batch(encoded, Tokenizer())
        output = target(**x)
        self.assertEqual(output['spans'].shape[1], 4)
        self.assertEqual(tuple(output['presence'].shape), (len(encoded), 4))
        self.assertEqual(output['role'].shape[-1], 5)
        loss = model.loss(output, labels, presence, roles)
        self.assertTrue(torch.isfinite(loss))
        optimizer = torch.optim.AdamW([p for p in target.parameters() if p.requires_grad], lr=.001)
        optimizer.zero_grad()
        loss.backward()
        for layer in [target.heads[2], target.heads[3], target.role_head, target.presence_head, target.focus_embedding]:
            self.assertIsNotNone(layer.weight.grad)
        before = target.heads[2].weight.detach().clone()
        optimizer.step()
        self.assertFalse(torch.equal(before, target.heads[2].weight))

    def test_negative_unit_does_not_become_field_absence_gold(self):
        row = example()
        encoded = model.encode(row, Tokenizer(), 32, 8, negative=True)
        self.assertTrue(all(window['role_label'] == -100 for window in encoded))
        self.assertTrue(all(window['presence'][1:] == [-100]*3 for window in encoded))
        self.assertTrue(all(tag == -100 for window in encoded for head in window['labels'][1:] for tag in head))
        self.assertTrue(all(tag in {-100, 0} for window in encoded for tag in window['labels'][0]))

    def test_oracle_quote_survives_and_empty_fields_are_gated_by_presence(self):
        row = example()
        item = model.inference_input(row)
        positions = [None, (0, 5), (6, 14), None]
        raw = [dict(positions=positions, tags=[[0, 1, 2, 0]]*4,
            probabilities=[[[.1,.8,.1]]*4]*4, presence=[1.,.2,.2,.2],
            role=[0.,1.,0.,0.,0.], contains_focus=True)]
        result = model.decode(item, raw, {f:.5 for f in model.LEARNED_FIELDS}, role_classes=[0,1])
        self.assertEqual(result['task_text'], row['fields']['source_text'])
        self.assertEqual(result['source_actor'], '')
        self.assertEqual(result['deadline_raw'], '')
        self.assertEqual(result['deliverable'], '')
        self.assertEqual(result['actor_role'], '')
        raw[0]['presence'][1] = .9
        self.assertEqual(model.decode(item, raw, role_classes=[0,1])['source_actor'], 'Phòng giả định')

    def test_prediction_input_is_invariant_to_answer_fields(self):
        row = example()
        expected = model.inference_input(row)
        for field in ['source_actor','actor_role','deadline_raw','deadline_iso','deadline_type','deliverable']:
            row['fields'][field] = 'ĐÁP ÁN BỊ ĐỔI'
        self.assertEqual(expected, model.inference_input(row))

    def test_quote_view_keeps_labels_but_removes_unrelated_context_and_rejects_outside_fields(self):
        row=example()
        row['context_text']+='\nNguồn lân cận'
        row['context_refs']=copy.deepcopy(row['context_refs'])
        row['context_refs'].append(dict(segment_id='SYNTHETIC_other',start=0,end=13,
            coordinate='raw_segment_text',source_location='synthetic:2'))
        selected=model.quote_view(row)
        self.assertEqual(selected['context_text'],row['fields']['source_text'])
        self.assertEqual(selected['fields'],row['fields'])
        self.assertEqual(len(row['context_refs']),2)
        row['evidence']['source_actor']=[row['context_refs'][-1]]
        with self.assertRaises(ValueError):model.quote_view(row)

    def test_unalignable_segmentation_keeps_exact_raw_offsets_and_logs_fallback(self):
        row = example()
        with patch.object(source, 'aligned_words', side_effect=ValueError('Không khớp chữ PDF.')):
            encoded = model.encode(row, Tokenizer(), 32, 8)
        self.assertTrue(all(w['alignment_mode'] == 'raw_whitespace_words_preserve_source_fallback' for w in encoded))
        spans = [span for w in encoded for span in w['positions'] if span is not None]
        self.assertEqual(max(b for a,b in spans), len(row['context_text']))
        self.assertEqual(row['context_text'][spans[0][0]:spans[0][1]], 'Phòng')

    def test_readiness_requires_nonempty_support_in_both_fixed_partitions(self):
        rows = [example('train'), example('dev')]
        self.assertTrue(training.readiness(rows)['coverage_ready'])
        rows[1]['fields']['source_actor'] = ''
        self.assertFalse(training.readiness(rows)['coverage_ready'])
        self.assertIn('dev:source_actor', training.readiness(rows)['missing_required_support'])

    def test_trainer_rejects_pending_packet_before_loading_a_model(self):
        with (patch.object(training.packet, 'load_approved', side_effect=ValueError('Chưa được người duyệt.')),
              patch.object(training, 'load_initial') as load):
            with self.assertRaisesRegex(ValueError, 'Chưa được người duyệt'):
                training.train(SimpleNamespace(approved=Path('synthetic/approved_fields_v1')))
            load.assert_not_called()

    def test_field_score_exposes_nonempty_errors_hidden_by_blank_accuracy(self):
        gold = [example('train'), example('dev')]
        gold[1]['fields']['source_actor'] = ''
        gold[1]['evidence']['source_actor'] = []
        predictions = [dict(source_actor='', evidence={}),dict(source_actor='', evidence={})]
        metric = model.score_field(gold, predictions, 'source_actor')
        self.assertEqual(metric['exact_match'], .5)
        self.assertEqual(metric['exact_match_nonempty'], 0.)
        self.assertEqual(metric['character_span']['f1'], 0.)


if __name__ == '__main__':
    unittest.main()
