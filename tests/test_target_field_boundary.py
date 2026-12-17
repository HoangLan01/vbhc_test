"""Kiểm thử tổng hợp head/biên/gate; không dùng làm kết quả nghiên cứu."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import target_field_boundary as model
import target_field_model as base
import task_extraction_model as source
import finetune_target_fields_balanced as training
from test_target_field_model import Tokenizer, example


def window(positions, probabilities, presence=.4, boundaries=None):
    return dict(positions=positions, probabilities=[probabilities]*4,
        boundaries=[boundaries or [[.8, .8] for _ in positions]]*4,
        presence=[presence]*4, role=[1., 0., 0., 0., 0.], contains_focus=True)


class BoundaryTests(unittest.TestCase):
    def test_joint_score_recovers_full_span_despite_presence_below_cutoff(self):
        row = example()
        item = model.inference_input(row)
        # BIO cuối cụm có xác suất thấp hơn: không chọn cụm ngắn vì mean cao.
        raw = [window([(0, 5), (6, 14)], [[.03, .95, .02], [.1, .05, .85]])]
        result = model.decode(item, raw, supported_fields=['source_actor'])
        self.assertEqual(result['source_actor'], 'Phòng giả định')
        self.assertEqual(result['evidence']['source_actor'][0]['end'], 14)
        self.assertEqual(result['task_text'], row['fields']['source_text'])

    def test_null_wins_when_tokens_and_boundaries_do_not_support_a_field(self):
        raw = [window([(0, 5), (6, 14)], [[.98, .01, .01]]*2,
            presence=.8, boundaries=[[.05, .05]]*2)]
        self.assertIsNone(model.best_span(raw, 1, .5))

    def test_orphan_I_cannot_start_span_and_threshold_penalizes_joint_score(self):
        raw = [window([(0, 5)], [[.3, .01, .69]], presence=.5, boundaries=[[.5, .5]])]
        self.assertIsNone(model.best_span(raw, 1, .5))
        raw = [window([(0, 5)], [[.4, .59, .01]], presence=.5, boundaries=[[.5, .5]])]
        self.assertIsNotNone(model.best_span(raw, 1, .1))
        self.assertIsNone(model.best_span(raw, 1, .8))

    def test_overlap_is_averaged_before_decoding_without_double_counting(self):
        raw = [window([(0, 5), (6, 14)], [[.03, .95, .02], [.1, .05, .85]])]
        expected = model.best_span(raw, 1, .5)
        duplicated = model.best_span(raw+copy.deepcopy(raw), 1, .5)
        self.assertEqual(expected, duplicated)
        split = [window([(0, 5)], [[.03, .95, .02]]),
                 window([(6, 14)], [[.1, .05, .85]])]
        self.assertEqual(model.best_span(split, 1, .5)[1:], expected[1:])

    def test_boundary_labels_skip_subtokens_and_mask_unknown_fields(self):
        import torch
        labels = torch.tensor([[[-100, 1, -100, 2, 0, 1, -100], [-100]*7]])
        target, known = model.boundary_targets(labels)
        self.assertEqual(target[0, 0, :, 0].tolist(), [0, 1, 0, 0, 0, 1, 0])
        self.assertEqual(target[0, 0, :, 1].tolist(), [0, 0, 0, 1, 0, 1, 0])
        self.assertFalse(known[0, 1].any())

    def test_unknown_fields_receive_no_boundary_or_presence_gradients(self):
        import torch
        output = dict(spans=torch.zeros((1, 4, 3, 3), requires_grad=True),
            boundaries=torch.zeros((1, 4, 3, 2), requires_grad=True),
            presence=torch.zeros((1, 4), requires_grad=True),
            role=torch.zeros((1, 5), requires_grad=True))
        labels = torch.full((1, 4, 3), -100)
        labels[0, 0, 1] = 0
        value = model.loss(output, labels, torch.tensor([[0, -100, -100, -100]]),
            torch.tensor([-100]), torch.ones(4), torch.ones(5))
        value.backward()
        self.assertIsNone(output['boundaries'].grad)
        self.assertEqual(output['presence'].grad[0, 1:].abs().sum().item(), 0)
        self.assertEqual(output['spans'].grad[0, 1:].abs().sum().item(), 0)

    def test_real_forward_step_and_exact_checkpoint_reload_on_tiny_local_encoder(self):
        import torch
        from transformers import RobertaConfig, RobertaModel
        torch.set_num_threads(2)
        def tiny():
            return RobertaModel(RobertaConfig(vocab_size=20, hidden_size=12, num_hidden_layers=2,
                num_attention_heads=2, intermediate_size=24, max_position_embeddings=96))
        with patch('transformers.AutoModel.from_pretrained', side_effect=lambda *a, **k: tiny()):
            initial = copy.deepcopy(source.create_model('SYNTHETIC', 1).state_dict())
            network = model.create_model('SYNTHETIC', 1, initial)
            self.assertTrue(torch.equal(network.heads[1].weight, initial['heads.1.weight']))
            rows = model.encode(example(), Tokenizer(), 48, 8)
            x, labels, presence, roles = model.batch(rows, Tokenizer())
            result = network(**x)
            self.assertEqual(result['boundaries'].shape, (*labels.shape, 2))
            objective = model.loss(result, labels, presence, roles, torch.ones(4), torch.ones(5))
            self.assertTrue(torch.isfinite(objective))
            objective.backward()
            for layer in [network.field_adapters[1][-1], network.boundary_heads[1], network.token_presence_head]:
                self.assertGreater(layer.weight.grad.abs().sum().item(), 0)
            torch.optim.AdamW([p for p in network.parameters() if p.requires_grad], lr=.001).step()
            network.eval()
            reloaded = model.create_model('SYNTHETIC', 0, network.state_dict()).eval()
            with torch.inference_mode():
                for key, value in network(**x).items():
                    self.assertTrue(torch.equal(value, reloaded(**x)[key]), key)
            bad_state = dict(network.state_dict())
            del bad_state['boundary_heads.1.weight']
            with self.assertRaises(RuntimeError):
                model.create_model('SYNTHETIC', 0, bad_state)

    def test_presence_pool_does_not_read_special_or_padding_tokens(self):
        import torch
        from transformers import RobertaConfig, RobertaModel
        tiny = RobertaModel(RobertaConfig(vocab_size=20, hidden_size=12, num_hidden_layers=1,
            num_attention_heads=2, intermediate_size=24, max_position_embeddings=64))
        with patch('transformers.AutoModel.from_pretrained', return_value=tiny):
            network = model.create_model('SYNTHETIC', 0).eval()
        captured = []
        handle = network.token_presence_head.register_forward_pre_hook(lambda m, args: captured.append(args[0]))
        with torch.inference_mode():
            result = network(input_ids=torch.tensor([[0, 2, 1]]), attention_mask=torch.tensor([[1, 1, 0]]),
                focus_mask=torch.zeros((1, 3), dtype=torch.long), word_mask=torch.zeros((1, 3), dtype=torch.bool))
        handle.remove()
        self.assertEqual(captured[0].abs().sum().item(), 0)
        self.assertTrue(torch.isfinite(result['presence']).all())

    def test_negative_units_still_have_unknown_fields(self):
        rows = model.encode(example(), Tokenizer(), 32, 8, negative=True)
        self.assertTrue(all(r['presence'][1:] == [-100]*3 for r in rows))
        self.assertTrue(all(t == -100 for r in rows for tags in r['labels'][1:] for t in tags))


if __name__ == '__main__':
    unittest.main()
