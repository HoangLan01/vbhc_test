"""Tải trọng số công khai theo revision cố định; không gửi dữ liệu dự án."""
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'apps/govdoc/backend'))
from ai_runtime import PHOBERT_REVISION,EMBEDDING_REVISION,sha256


def main():
    from huggingface_hub import snapshot_download
    models=[('vinai/phobert-base',PHOBERT_REVISION,'phobert-base',
             ['config.json','pytorch_model.bin','bpe.codes','vocab.txt','tokenizer.json']),
            ('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',EMBEDDING_REVISION,'multilingual-minilm',
             ['config.json','model.safetensors','tokenizer.json','tokenizer_config.json','special_tokens_map.json',
              'sentencepiece.bpe.model','unigram.json','sentence_bert_config.json','modules.json',
              'config_sentence_transformers.json','1_Pooling/config.json'])]
    records=[]
    for repo,revision,name,files in models:
        target=ROOT/'models/pretrained'/name
        snapshot_download(repo,revision=revision,local_dir=str(target),allow_patterns=files,max_workers=2)
        records.append(dict(model=repo,revision=revision,path=str(target.relative_to(ROOT)),
                            files={str(p.relative_to(target)):sha256(p) for p in target.rglob('*')
                                   if p.is_file() and '.cache' not in p.parts}))
    path=ROOT/'models/pretrained/public_models_manifest.json'
    payload=dict(local_inference_only=True,models=records)
    if path.exists() and json.loads(path.read_text(encoding='utf-8'))!=payload:
        raise ValueError('Artifact model đã thay đổi; giữ manifest cũ để điều tra.')
    if not path.exists():
        path.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Pinned public models ready; no project data uploaded.')


if __name__=='__main__':main()
