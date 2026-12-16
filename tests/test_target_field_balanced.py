"""Kiểm thử cơ chế chống trả trống và lịch LR/warm-up bằng tensor/model tổng hợp."""
import unittest
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import target_field_model as model_code
import finetune_target_fields_balanced as training


class BalancedTests(unittest.TestCase):
    def test_focal_loss_suppresses_easy_O_but_preserves_positive_and_masked_gradients(self):
        import torch
        def compute(truth):
            spans=torch.tensor([[[[8.,-4.,-4.]]]*4],requires_grad=True)
            labels=torch.full((1,4,1),-100);labels[0,1,0]=truth
            output=dict(spans=spans,presence=torch.zeros((1,4),requires_grad=True),role=torch.zeros((1,5),requires_grad=True))
            value=training.focal_loss(output,labels,torch.full((1,4),-100),torch.tensor([-100]),torch.ones(4),torch.ones(5))
            value.backward()
            return value.item(),spans.grad
        empty,_=compute(0)
        missed,gradient=compute(1)
        self.assertGreater(missed,empty+1)
        self.assertTrue((gradient[0,2]==0).all())
        self.assertLess(gradient[0,1,0,1].item(),0)

    def test_warmup_freezes_encoder_then_only_reenables_selected_layers_and_focus(self):
        import torch
        from transformers import RobertaConfig,RobertaModel
        tiny=RobertaModel(RobertaConfig(vocab_size=20,hidden_size=12,num_hidden_layers=2,
            num_attention_heads=2,intermediate_size=24,max_position_embeddings=64))
        with patch('transformers.AutoModel.from_pretrained',return_value=tiny):
            model=model_code.create_model('SYNTHETIC',1)
        groups,ids=training.optimizer_groups(model,1e-5,1e-3)
        rates={g['name']:g['lr'] for g in groups}
        self.assertEqual(rates['encoder'],1e-5)
        self.assertEqual(rates['new_heads'],1e-3)
        self.assertEqual(rates['old_BIO_heads'],5e-5)
        actor_groups,_=training.optimizer_groups(model,1e-5,1e-3,2e-4)
        self.assertEqual({g['name']:g['lr'] for g in actor_groups}['actor_BIO_head'],2e-4)
        all_ids=[id(p) for g in groups for p in g['params']]
        self.assertEqual(len(all_ids),len(set(all_ids)))
        training.set_stage(model,ids,True)
        self.assertFalse(any(p.requires_grad for p in model.encoder.parameters()))
        self.assertFalse(model.focus_embedding.weight.requires_grad)
        self.assertTrue(model.heads[2].weight.requires_grad)
        training.set_stage(model,ids,False)
        self.assertFalse(next(model.encoder.encoder.layer[0].parameters()).requires_grad)
        self.assertTrue(next(model.encoder.encoder.layer[1].parameters()).requires_grad)
        self.assertTrue(model.focus_embedding.weight.requires_grad)


if __name__=='__main__':unittest.main()
