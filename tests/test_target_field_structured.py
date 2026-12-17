"""Fixture tổng hợp cho full-span/null; không tạo nhãn hoặc metric nghiên cứu."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import target_field_structured as model
from test_target_field_model import example, Tokenizer


def raw_window(bios, boundaries, presence=.9, positions=None):
    return dict(positions=positions or [(0,5),(6,14)][:len(bios)], probabilities=[bios]*4,
        boundaries=[boundaries]*4, presence=[presence]*4, contains_focus=True, role=[1.,0.,0.,0.,0.])


class StructuredTests(unittest.TestCase):
    def test_full_span_beats_truncated_prefix_and_preserves_source_evidence(self):
        row = example()
        # Từ cuối không chắc BIO bằng từ đầu, nhưng end-head nêu đúng biên cuối.
        raw = [raw_window([[.02,.96,.02],[.45,.05,.5]], [[.99,.01],[.01,.99]])]
        result = model.decode(model.inference_input(row),raw,
            {f:.1 for f in model.LEARNED_FIELDS},supported_fields=['source_actor'])
        self.assertEqual(result['source_actor'], 'Phòng giả định')
        self.assertEqual(result['evidence']['source_actor'][0]['end'],14)
        self.assertEqual(result['task_text'], row['fields']['source_text'])

    def test_high_presence_alone_cannot_override_null_with_weak_boundaries(self):
        raw = [raw_window([[.34,.33,.33]]*2, [[.05,.05]]*2, presence=.95)]
        self.assertIsNone(model.best_span(raw,1,.01))

    def test_null_prior_does_not_inflate_with_number_of_candidates(self):
        import torch
        for n in [1,5,30]:
            logits,_,_ = model.span_distribution(torch.zeros((n,3)),torch.zeros((n,2)),torch.tensor(0.))
            self.assertAlmostEqual(float(logits.softmax(0)[0]),.5,places=6)

    def test_raw_logits_do_not_lose_large_boundary_scores_to_sigmoid_rounding(self):
        import torch
        bio=torch.tensor([[0.,2.,-1.],[0.,-1.,2.]],dtype=torch.float64)
        boundaries=torch.tensor([[30.,-30.],[-30.,30.]],dtype=torch.float64)
        presence=torch.tensor(-20.,dtype=torch.float64)
        logits,_,_=model.span_distribution(bio,boundaries,presence)
        raw=[dict(positions=[(0,5),(6,14)],bio_logits=[bio.tolist()]*4,
            boundary_logits=[boundaries.tolist()]*4,presence_logits=[float(presence)]*4)]
        candidate=model.best_span(raw,1,.1)
        self.assertIsNotNone(candidate)
        self.assertAlmostEqual(candidate[0][0],float(logits.softmax(0).max()),places=12)

    def test_training_and_inference_use_identical_distribution(self):
        import torch
        bio = torch.tensor([[0.,2.,-1.],[0.,-1.,2.]],dtype=torch.float64)
        boundary = torch.tensor([[3.,-3.],[-3.,3.]],dtype=torch.float64)
        presence = torch.tensor(1.,dtype=torch.float64)
        logits,starts,ends = model.span_distribution(bio,boundary,presence)
        probabilities = logits.softmax(0)
        raw = [raw_window(bio.softmax(-1).tolist(), boundary.sigmoid().tolist(),float(presence.sigmoid()))]
        selected = model.best_span(raw,1,.01)
        self.assertIsNotNone(selected)
        self.assertAlmostEqual(selected[0][0],float(probabilities.max()),places=7)
        self.assertEqual(selected[1:],(0,14))

    def test_exact_span_loss_penalizes_incorrect_end_and_null_loss_suppresses_field(self):
        import torch
        boundary = torch.zeros((3,2),requires_grad=True)
        presence = torch.tensor(0.,requires_grad=True)
        bio = torch.zeros((3,3))
        logits,starts,ends = model.span_distribution(bio,boundary,presence)
        gold = int(((starts==0)&(ends==2)).nonzero().flatten()[0])+1
        value = torch.nn.functional.cross_entropy(logits.unsqueeze(0),torch.tensor([gold]))
        value.backward()
        self.assertLess(boundary.grad[2,1].item(),0)
        self.assertGreater(boundary.grad[0,1].item(),0)
        self.assertLess(presence.grad.item(),0)
        boundary.grad = None;presence.grad = None
        logits,_,_ = model.span_distribution(bio,boundary,presence)
        torch.nn.functional.cross_entropy(logits.unsqueeze(0),torch.tensor([0])).backward()
        self.assertGreater(presence.grad.item(),0)
        self.assertTrue((boundary.grad>=0).all())

    def test_unknown_and_multispan_are_not_rewritten_as_absent_or_single_span(self):
        self.assertEqual(model.supervision([-100]*5),('unknown',None))
        self.assertEqual(model.supervision([-100,0,-100,0]),('absent',None))
        self.assertEqual(model.supervision([-100,1,-100,2,0]),('single_span',(0,1)))
        self.assertEqual(model.supervision([1,0,1])[0],'multiple_runs_BIO_only')
        self.assertEqual(model.supervision([1]+[2]*128)[0],'too_long_BIO_only')

    def test_unknown_fields_have_no_auxiliary_gradients(self):
        import torch
        output=dict(spans=torch.zeros((1,4,3,3),requires_grad=True),
            boundaries=torch.zeros((1,4,3,2),requires_grad=True),
            presence=torch.zeros((1,4),requires_grad=True),role=torch.zeros((1,5),requires_grad=True))
        labels=torch.full((1,4,3),-100);labels[0,0,1]=0
        loss=model.loss(output,labels,torch.tensor([[0,-100,-100,-100]]),
            torch.tensor([-100]),torch.ones(4),torch.ones(5))
        loss.backward()
        self.assertIsNone(output['boundaries'].grad)
        self.assertEqual(output['presence'].grad[0,1:].abs().sum().item(),0)
        self.assertEqual(output['spans'].grad[0,1:].abs().sum().item(),0)

    def test_window_clipping_does_not_teach_fragment_as_complete_span(self):
        row=example()
        row['fields']['deliverable']=row['fields']['source_text']
        row['evidence']['deliverable']=copy.deepcopy(row['evidence']['source_text'])
        rows=model.encode(row,Tokenizer(),12,2)
        self.assertGreater(len(rows),1)
        self.assertTrue(all(not r['structured_eligible'][3] for r in rows))
        self.assertTrue(all(any(v>0 for v in r['labels'][3]) for r in rows))
        summary=model.supervision_summary(rows)
        self.assertEqual(summary['deliverable']['clipped_window_BIO_only'],len(rows))
        x,_,_,_=model.batch(rows,Tokenizer())
        self.assertFalse(x['structured_eligible'][:,3].any())

    def test_overlapping_duplicate_windows_do_not_change_span_posterior(self):
        raw=[raw_window([[.02,.96,.02],[.1,.05,.85]],[[.99,.01],[.01,.99]])]
        a=model.best_span(raw,1,.1)
        b=model.best_span(raw+copy.deepcopy(raw),1,.1)
        self.assertEqual(a,b)
        self.assertIsNone(model.best_span([],1,.1))
        with self.assertRaises(ValueError):model.best_span(raw,1,0)


if __name__=='__main__':unittest.main()
