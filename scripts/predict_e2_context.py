"""Nạp E2 head cục bộ và kiểm tra lại DEV; không dùng TEST hoặc sửa ứng dụng."""
import argparse
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'apps/govdoc/backend'))
from ai_runtime import PhoBERTDetector,segment_words,sha256,binary_metric
from e2_context import source_documents,build_context,VERSION
from train_task_phobert import load_train_dev
from train_e2_context import load_fixed_e1,balanced_accuracy


class E2ContextPredictor:
    def __init__(self,run):
        import torch
        self.run=Path(run).resolve()
        self.manifest=json.loads((self.run/'run_manifest.json').read_text(encoding='utf-8'))
        complete=json.loads((self.run/'completion.json').read_text(encoding='utf-8'))
        if self.manifest['scope']!='E2_CONTEXT_HEAD_DEV_ONLY_NOT_E5' or complete['status']!='complete':
            raise ValueError('Không nạp E2 smoke hoặc run chưa hoàn tất.')
        if self.manifest['context_policy']!=VERSION:raise ValueError('Phiên bản ngữ cảnh không khớp.')
        for name,h in complete['output_hashes'].items():
            if sha256(self.run/name)!=h:raise ValueError('Artifact E2 đã thay đổi.')
        base=ROOT/self.manifest['base_e1_run']
        if sha256(base/'checkpoint/ai_manifest.json')!=self.manifest['base_checkpoint_manifest_sha256']:
            raise ValueError('Encoder nguồn đã thay đổi.')
        self.detector=PhoBERTDetector(base/'checkpoint')
        state=torch.load(self.run/'e2_head.pt',map_location='cpu',weights_only=True)
        self.mean,self.std=state['mean'],state['std']
        self.head=torch.nn.Sequential(torch.nn.Linear(state['input_dim'],128),torch.nn.ReLU(),torch.nn.Dropout(.1),torch.nn.Linear(128,2))
        self.head.load_state_dict(state['state_dict']);self.head.eval()

    def predict(self,rows):
        import torch
        result=[]
        with torch.inference_mode():
            for row in rows:
                vectors=[]
                for key in ['task_text','context_text']:
                    encoded=self.detector.tokenizer(segment_words(row[key]),max_length=128,truncation=True,return_tensors='pt')
                    hidden=self.detector.model.roberta(**encoded).last_hidden_state
                    mask=encoded['attention_mask'].clone();mask[:,0]=0
                    mask[0,int(encoded['attention_mask'][0].sum())-1]=0
                    vectors.append(((hidden*mask.unsqueeze(-1)).sum(1)/mask.sum(1).clamp(min=1).unsqueeze(-1))[0])
                features=torch.cat(vectors+[torch.tensor(row['features'])])
                p=self.head(((features-self.mean)/self.std).unsqueeze(0)).softmax(-1)[0,1].item()
                result.append(dict(annotation_unit_id=row['annotation_unit_id'],pred_commune_oracle=str(int(p>=.5)),e2_probability=p))
        return result


def verify(run):
    model=E2ContextPredictor(run)
    data,hashes=load_train_dev()
    source_path=ROOT/'data/processed/candidate_segments.csv'
    expected=model.manifest['source_hashes']
    if any(hashes[k]!=expected[k] for k in hashes) or sha256(source_path)!=expected['candidate_segments']:
        raise ValueError('Gold/split/source đã thay đổi.')
    source=source_documents(source_path,{r['document_id'] for r in data['dev']})
    context=[build_context(r,source[r['document_id']]) for r in data['dev']]
    predicted=model.predict(context)
    old=json.loads((model.run/'dev_predictions.json').read_text(encoding='utf-8'))
    if [r['annotation_unit_id'] for r in predicted]!=[r['annotation_unit_id'] for r in old]:raise ValueError('ID DEV khác.')
    max_difference=max(abs(a['e2_probability']-b['e2_probability']) for a,b in zip(predicted,old))
    if max_difference>1e-5 or any(a['pred_commune_oracle']!=b['pred_commune_oracle'] for a,b in zip(predicted,old)):
        raise ValueError('Checkpoint nạp lại không tái lập prediction.')
    frozen,_=load_fixed_e1(ROOT/model.manifest['base_e1_run'],hashes)
    if any(r['frozen_pred_task_present']!=frozen[r['annotation_unit_id']]['pred_task_present'] for r in old):
        raise ValueError('E1 đã thay đổi.')
    oracle=[r for r in old if r['gold_task_present']=='1']
    metrics=binary_metric([int(r['gold_commune_relevance']) for r in oracle],[int(r['pred_commune_oracle']) for r in oracle])
    best=json.loads((model.run/'best_dev_metrics.json').read_text(encoding='utf-8'))
    if metrics!=best['E2_oracle']:raise ValueError('Metric không khớp prediction.')
    report=dict(scope='E2_DEV_RELOAD_CHECK_NOT_TEST',status='passed',dev_units=len(old),oracle_units=len(oracle),
                E2_oracle=metrics,balanced_accuracy=balanced_accuracy(metrics),max_probability_difference=max_difference,
                e1_unchanged=True,sources_unchanged=True,test_used=False)
    target=model.run/'reload_verification.json'
    if not target.exists():
        target.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    verify(parser.parse_args().run)
