"""Chạy trọn một epoch bằng model/dữ liệu tổng hợp trong thư mục tạm, không là số đo thật."""
import copy
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import test_train_dev_task_proposals as fixtures
from test_target_field_model import Tokenizer
import target_field_packet as packets
import task_extraction_model as external
import finetune_target_fields as training


class TrainingIntegrationTests(unittest.TestCase):
    setUp = fixtures.ProposalTests.setUp
    tearDown = fixtures.ProposalTests.tearDown
    write = fixtures.ProposalTests.write
    make = fixtures.ProposalTests.make

    def test_one_epoch_resumes_checkpoint_and_selects_only_synthetic_DEV(self):
        self.run_training()

    def test_boundary_trainer_runs_epoch_and_saves_reproducible_architecture(self):
        self.run_training(boundary=True)

    def test_structured_trainer_uses_each_window_once_and_persists_decoder(self):
        self.run_training(boundary=True, structured=True)

    def run_training(self, boundary=False, structured=False):
        if boundary:
            import finetune_target_fields_balanced as training
        else:
            import finetune_target_fields as training
        import torch
        from transformers import RobertaConfig, RobertaModel
        torch.set_num_threads(2)
        text = 'Giao Phòng mẫu chủ trì gửi báo cáo trước ngày 20/12/2026.'
        self.units[2]['unit_text'] = text
        self.segments[2]['segment_text'] = text
        self.write(self.root/'data/processed/candidate_segments.csv', self.segments)
        source, _ = self.make()
        packet, _ = packets.build(source, root=self.root)
        approved = packets.accept(packet, packets.core.human.io.sha256(packet/'packet_manifest.json'),
            'SYNTHETIC_R', 'Chấp nhận fixture tổng hợp.', 'Đồng ý fixture.', root=self.root)
        base = self.root/'models/pretrained/synthetic_tiny'
        base.mkdir(parents=True)
        (base/'marker.txt').write_text('SYNTHETIC MODEL ONLY')
        checkpoint = self.root/'results/synthetic_external/checkpoint'
        checkpoint.mkdir(parents=True)
        tiny = RobertaModel(RobertaConfig(vocab_size=20, hidden_size=12, num_hidden_layers=2,
            num_attention_heads=2, intermediate_size=24, max_position_embeddings=96))
        with patch('transformers.AutoModel.from_pretrained', return_value=tiny):
            initial = external.create_model(base, 1)
        torch.save(initial.state_dict(), checkpoint/'model.pt')
        metadata = dict(scope='EXTERNAL_OTA_TRANSFER_PILOT_NOT_TARGET_TRAINING', pretrained=str(base.relative_to(self.root)),
            artifact_hashes={'model.pt': packets.core.human.io.sha256(checkpoint/'model.pt')},
            source_hashes={str((base/'marker.txt').relative_to(self.root)): packets.core.human.io.sha256(base/'marker.txt')})
        (checkpoint/'extractor_manifest.json').write_text(json.dumps(metadata), encoding='utf-8')
        scripts = self.root/'scripts'
        scripts.mkdir()
        actual_script = Path(training.__file__)
        for name in ['finetune_target_fields.py','target_field_model.py','target_field_packet.py',
                     'target_field_rules.py','task_extraction_model.py', 'finetune_target_fields_balanced.py',
                     'target_field_boundary.py','target_field_structured.py','compare_target_field_dev.py']:
            (scripts/name).write_bytes((actual_script.parent/name).read_bytes())
        common = training.common if boundary else training
        actual_loader, actual_initial = packets.load_approved, common.load_initial
        args = SimpleNamespace(approved=approved, checkpoint=checkpoint, threads=2, seed=43, epochs=1,
            batch_size=2, max_length=48, overlap=8, train_layers=1, learning_rate=.001)
        if boundary:
            args.architecture = 'structured_span_v2' if structured else 'boundary_joint_v1'
            args.warmup_epochs = 0
            args.head_learning_rate = .001
            args.actor_learning_rate = .001
            args.input_mode = 'quote'
        with (patch.object(training, 'ROOT', self.root),
              patch.object(training, '__file__', str(scripts/Path(training.__file__).name)),
              patch.object(packets, 'load_approved', side_effect=lambda p: actual_loader(p, self.root)),
              patch.object(common, 'load_initial', side_effect=lambda p: actual_initial(p, self.root)),
              patch('transformers.AutoTokenizer.from_pretrained', return_value=Tokenizer()),
              patch('transformers.AutoModel.from_pretrained', return_value=tiny), redirect_stdout(io.StringIO())):
            training.train(args)
        run_root = 'target_field_structured_v2' if structured else 'target_field_boundary_v1' if boundary else 'target_field_finetune'
        completed = list((self.root/'results'/run_root).glob('*/completion.json'))
        self.assertEqual(len(completed), 1)
        completion = packets.core.human.read_json(completed[0])
        self.assertEqual(completion['status'], 'complete')
        self.assertFalse(completion['target_holdout_used'])
        selected = packets.core.human.read_json(completed[0].parent/'checkpoint/target_extractor_manifest.json')
        self.assertEqual(selected['best_epoch'], 1)
        if boundary:
            self.assertEqual(selected['architecture'], args.architecture)
            self.assertTrue((completed[0].parent/'target_field_boundary.py').is_file())
        if structured:
            folder = completed[0].parent
            indices = packets.core.human.read_json(folder/'train_draw_indices_epoch_1.json')
            inventory = packets.core.human.read_json(folder/'training_inventory.json')
            self.assertEqual(sorted(indices), list(range(len(inventory))))
            self.assertTrue(all(r['weight']==1. for r in inventory))
            self.assertEqual(selected['decoder']['name'], 'structured_span_posterior_vs_null')
            self.assertTrue((folder/'target_field_structured.py').is_file())
        self.assertEqual(set(selected['thresholds']), {'source_actor','deadline_raw','deliverable'})
        predictions = packets.core.human.read_json(completed[0].parent/'dev_predictions_epoch_1.json')
        rows, _, _ = actual_loader(approved, self.root)
        dev = [r for r in rows if r['split'] == 'dev']
        self.assertEqual(predictions[0]['task_text'], dev[0]['fields']['source_text'])
        if structured:
            import target_field_structured as model
            with patch('transformers.AutoModel.from_pretrained',return_value=tiny):
                reloaded=model.create_model(base,0,torch.load(folder/'checkpoint/model.pt',weights_only=True))
            recomputed=[]
            for row in dev:
                item=model.inference_input(model.quote_view(row))
                raw=model.infer_raw(reloaded,Tokenizer(),item,args.max_length,args.overlap)
                recomputed.append(model.decode(item,raw,selected['thresholds'],model.LEARNED_FIELDS,selected['role_classes']))
            self.assertEqual(predictions,recomputed)
        self.assertTrue(all(packets.core.human.io.sha256(completed[0].parent/name) == expected
            for name, expected in completion['outputs'].items()))


if __name__ == '__main__':
    unittest.main()
