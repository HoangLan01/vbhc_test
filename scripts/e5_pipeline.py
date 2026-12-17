"""Pipeline E5 cục bộ từ PDF gốc; khóa cấu hình, giữ toàn bộ output, không đọc gold."""
import argparse
import csv
import gc
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):digest.update(block)
    return digest.hexdigest()


def write(path,value):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)


def check(hashes,root=ROOT):
    for name,digest in hashes.items():
        p=(root/name).resolve()
        if not p.is_relative_to(root) or sha(p)!=digest:raise ValueError('Nguồn/code/model khác lock: '+name)


def lock(config_path,output,root=ROOT):
    root=Path(root).resolve();cfg=json.loads(Path(config_path).read_text(encoding='utf-8'))
    if not Path(output).resolve().is_relative_to(root/'evidence') or Path(output).exists():raise ValueError('Lock phải mới trong evidence.')
    with (root/cfg['documents']).open(encoding='utf-8-sig',newline='') as f:
        # Chỉ whitelist metadata nguồn. Không đọc nhãn unit/task hoặc quote gold.
        docs=[{k:r[k] for k in ['document_id','filename','file_sha256']} for r in csv.DictReader(f)]
    if len({d['document_id'] for d in docs})!=len(docs) or not docs:raise ValueError('Danh sách tài liệu rỗng/trùng.')
    paths=[root/cfg['documents'],Path(config_path),root/'config/units.json']
    paths += [root/'scripts'/n for n in ['e5_pipeline.py','workflow.py','target_field_structured.py',
        'target_field_boundary.py','target_field_model.py','target_field_packet.py','target_field_rules.py',
        'task_extraction_model.py','task_routing_model.py','task_workbench_core.py',
        'evaluate_task_gold.py','e5_matching.py','prepare_e5_coverage_packet.py']]
    paths += [root/'apps/govdoc/backend/ai_runtime.py']
    from importlib.metadata import version
    versions={p:version(p) for p in ['torch','transformers','underthesea','PyMuPDF','pytesseract']}
    import workflow
    import pytesseract
    workflow.configure_tesseract()
    versions['tesseract']=str(pytesseract.get_tesseract_version())
    if not {'vie','eng'}.issubset(set(pytesseract.get_languages())):raise ValueError('Tesseract thiếu vie/eng.')
    for key in ['detector','extractor','embedding']:
        directory=(root/cfg[key]).resolve()
        if not directory.is_relative_to(root):raise ValueError('Model ngoài workspace.')
        paths.extend(p for p in directory.rglob('*') if p.is_file())
    meta=json.loads((root/cfg['extractor']/'target_extractor_manifest.json').read_text(encoding='utf-8'))
    completion=json.loads((root/cfg['extractor']).parent.joinpath('completion.json').read_text(encoding='utf-8'))
    if meta['architecture']!='structured_span_v2' or completion['status']!='complete':raise ValueError('Cần structured checkpoint complete.')
    check(meta['source_hashes'],root)
    check({str((root/cfg['extractor']).parent.joinpath(n).relative_to(root)):h for n,h in completion['outputs'].items()},root)
    paths.extend(p for p in (root/meta['pretrained']).rglob('*') if p.is_file())
    paths += [root/cfg['extractor']/'..'/'completion.json']
    catalog=json.loads((root/'config/units.json').read_text(encoding='utf-8'))
    import task_workbench_core as routing
    routing.validate_config(catalog,root)
    paths += [root/u['source_file'] for u in catalog['units']]
    for d in docs:
        source=(root/d['filename']).resolve()
        if not source.is_file():source=(root/'data/raw'/d['filename']).resolve()
        if not source.is_relative_to(root) or sha(source)!=d['file_sha256']:raise ValueError('PDF nguồn thiếu/khác hash.')
        d['filename']=str(source.relative_to(root));paths.append(source)
    hashes={str(p.resolve().relative_to(root)):sha(p.resolve()) for p in paths}
    value=dict(created_utc=datetime.now(timezone.utc).isoformat(),configuration=cfg,documents=docs,
        source_hashes=hashes,versions=versions,extractor_thresholds=meta['thresholds'],
        extractor_role_classes=meta['role_classes'],extractor_pretrained=meta['pretrained'],
        extractor_max_length=meta['max_length'],extractor_overlap=meta['overlap'],
        gold_used_for_prediction=False,scope='E5_RAW_DOCUMENTS_EXPLORATORY_LOCK',
        selection='frozen_existing_models_DEV_selected_and_predeclared_segmentation_routing_no_new_training',
        independent_test=False)
    Path(output).parent.mkdir(parents=True,exist_ok=True);check(hashes,root);write(output,value)
    return value


def parse_pdf(path,document_id):
    """Tái trích xuất thật; không dùng snapshot gold làm text đầu vào."""
    import pymupdf
    import workflow
    segments=[];pages=[]
    with pymupdf.open(path) as pdf:
        for ip,page in enumerate(pdf,1):
            blocks=[(b[1],b[0],workflow.stripped(b[4])) for b in page.get_text('blocks')
                    if len(b)>=5 and isinstance(b[4],str) and workflow.stripped(b[4])]
            blocks.sort(key=lambda b:(round(b[0]/8),b[1]))
            native_characters=len(' '.join(b[2] for b in blocks))
            method='native'
            if native_characters<30:
                text=workflow.stripped(workflow.ocr_page(page));method='ocr'
                blocks=[(0,0,text)] if text else []
            for ib,(_,_,text) in enumerate(blocks,1):
                location=f'page:{ip}/OCR' if method=='ocr' else f'page:{ip}/block:{ib}'
                key=hashlib.sha256((document_id+'|'+location+'|'+text).encode('utf-8')).hexdigest()[:20]
                segments.append(dict(document_id=document_id,segment_id='E5RAW_'+key,source_location=location,
                    segment_text=text,source_method=method))
            pages.append(dict(document_id=document_id,page=ip,native_characters=native_characters,
                method=method,extracted_blocks=len(blocks),empty_after_extraction=not blocks))
    return segments,pages


def detection_pieces(segments,detector):
    from ai_runtime import split_source_text,segment_words
    pieces=[]
    for segment in segments:
        for match in re.finditer(r'[^\n;]+',segment['segment_text']):
            fits=lambda t:len(detector.tokenizer(segment_words(t))['input_ids'])<=detector.manifest['max_length']
            for part in split_source_text(match[0],fits):
                start=match.start()+part['start'];end=match.start()+part['end']
                pieces.append(dict(document_id=segment['document_id'],segment_id=segment['segment_id'],
                    source_location=segment['source_location'],start=start,end=end,text=part['text']))
    return pieces


def extraction_input(piece,prediction_id):
    ref={k:piece[k] for k in ['segment_id','start','end','source_location']}
    ref['coordinate']='raw_segment_text'
    return dict(task_id=prediction_id,document_id=piece['document_id'],context_text=piece['text'],
        context_refs=[ref],source_text=piece['text'],source_refs=[ref])


def run(lock_path,output,root=ROOT):
    root=Path(root).resolve();output=Path(output).resolve();lock_path=Path(lock_path).resolve()
    if not output.is_relative_to(root/'results') or output.exists():raise ValueError('Output phải mới, nằm trong results.')
    selected=json.loads(lock_path.read_text(encoding='utf-8'));check(selected['source_hashes'],root)
    cfg=selected['configuration'];output.mkdir(parents=True,exist_ok=False)
    write(output/'selection_lock.json',selected)
    sys.path.insert(0,str(root/'apps/govdoc/backend'))
    from ai_runtime import PhoBERTDetector,EmbeddingEncoder
    import torch
    torch.set_num_threads(cfg['threads'])
    segments=[];page_rows=[];pieces=[];accepted=[];predictions=[]
    log_path=output/'inference.jsonl'
    with log_path.open('x',encoding='utf-8') as log:
        def event(value):log.write(json.dumps(value,ensure_ascii=False)+'\n');log.flush()
        for index,d in enumerate(selected['documents'],1):
            parsed,pages=parse_pdf(root/d['filename'],d['document_id'])
            segments+=parsed;page_rows+=pages
            event(dict(phase='raw_extraction',document_id=d['document_id'],pages=pages,segments=len(parsed)))
            print(json.dumps(dict(phase='raw_extraction',documents=index,total=len(selected['documents']))),flush=True)
        write(output/'source_segments.json',segments);write(output/'source_pages.json',page_rows)
        detector=PhoBERTDetector(root/cfg['detector'],threads=cfg['threads'])
        pieces=detection_pieces(segments,detector)
        for i in range(0,len(pieces),32):
            block=pieces[i:i+32];results=detector.predict([p['text'] for p in block])
            if len(results)!=len(block):raise ValueError('Detector trả thiếu kết quả.')
            for piece,result in zip(block,results):
                event(dict(phase='detection',document_id=piece['document_id'],segment_id=piece['segment_id'],
                    start=piece['start'],end=piece['end'],prediction=result))
                if result['pred_commune_relevance']=='1':accepted.append(piece)
            if i%320==0:print(json.dumps(dict(phase='detection',done=min(i+32,len(pieces)),total=len(pieces))),flush=True)
        del detector;gc.collect()
        import target_field_structured as extractor
        from transformers import AutoTokenizer
        tokenizer=AutoTokenizer.from_pretrained(root/selected['extractor_pretrained'],use_fast=False,local_files_only=True)
        network=extractor.create_model(root/selected['extractor_pretrained'],0,
            torch.load(root/cfg['extractor']/'model.pt',map_location='cpu',weights_only=True))
        for i,piece in enumerate(accepted,1):
            pid='E5PRED_'+hashlib.sha256((piece['document_id']+'|'+piece['segment_id']+'|'+str(piece['start'])+'|'+str(piece['end'])).encode()).hexdigest()[:20]
            item=extraction_input(piece,pid)
            raw=extractor.infer_raw(network,tokenizer,item,selected['extractor_max_length'],selected['extractor_overlap'])
            prediction=extractor.decode(item,raw,selected['extractor_thresholds'],extractor.LEARNED_FIELDS,selected['extractor_role_classes'])
            prediction.update(source_text=piece['text'],commune_relevance='1')
            predictions.append(prediction);event(dict(phase='field_extraction',task_id=pid,document_id=piece['document_id']))
            if i%50==0:print(json.dumps(dict(phase='field_extraction',done=i,total=len(accepted))),flush=True)
        del network;gc.collect()
        from task_routing_model import Router
        catalog=json.loads((root/'config/units.json').read_text(encoding='utf-8'))
        encoder=EmbeddingEncoder(root/cfg['embedding']) if cfg['routing_method']!='rule' else None
        router=Router(catalog,sha(root/'config/units.json'),encoder,cfg['similarity_threshold'],cfg['similarity_margin'],cfg['hybrid_alpha'])
        for prediction in predictions:
            prediction.update(router.predict(prediction['task_text'],cfg['routing_as_of'],cfg['routing_method']))
            event(dict(phase='routing',task_id=prediction['task_id'],pred_unit=prediction['pred_unit'],abstain=prediction['abstain']))
    check(selected['source_hashes'],root)
    ids=[p['task_id'] for p in predictions]
    if len(set(ids))!=len(ids):raise ValueError('Trùng prediction ID.')
    by_id={s['segment_id']:s for s in segments}
    import prepare_e5_coverage_packet as provenance
    for prediction in predictions:
        for field,refs in prediction['evidence'].items():
            if provenance.literal(refs,by_id,prediction['document_id'])!=prediction[field]:raise ValueError('Field khác nguồn mới trích xuất.')
    write(output/'predictions.json',predictions)
    hashes=dict(selected['source_hashes']);hashes[str(lock_path.relative_to(root))]=sha(lock_path)
    hashes[str((output/'source_segments.json').relative_to(root))]=sha(output/'source_segments.json')
    manifest=dict(status='complete',synthetic=False,prediction_scope='E5_RAW_DOCUMENTS_END_TO_END',input_kind='raw_documents',
        method='phobert_detector_structured_fields_'+cfg['routing_method'],gold_used_for_prediction=False,
        source_hashes=hashes,log_path=str(log_path.relative_to(root)),log_sha256=sha(log_path),
        prediction_count=len(predictions),predictions_sha256=sha(output/'predictions.json'),
        document_ids=[d['document_id'] for d in selected['documents']],
        source_segments_path=str((output/'source_segments.json').relative_to(root)),
        source_segments_sha256=sha(output/'source_segments.json'),page_count=len(page_rows),
        OCR_pages=sum(p['method']=='ocr' for p in page_rows),detection_pieces=len(pieces),
        task_boundary_method='raw_block_semicolon_and_token_limit_split_then_learned_detection_not_gold_quote',
        independent_test=False,metric_created=False,selection_lock_sha256=sha(lock_path))
    write(output/'prediction_manifest.json',manifest)
    write(output/'completion.json',dict(status='complete',gold_used_for_prediction=False,training_started=False,
        outputs={p.name:sha(p) for p in output.iterdir() if p.is_file()}))
    print(json.dumps(dict(completed=str(output.relative_to(root)),predictions=len(predictions),pages=len(page_rows))),flush=True)
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='action',required=True)
    a=sub.add_parser('lock');a.add_argument('--config',type=Path,default=ROOT/'config/e5_pipeline.json');a.add_argument('--output',type=Path,required=True)
    a=sub.add_parser('run');a.add_argument('--lock',type=Path,required=True);a.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.action=='lock':lock(args.config,args.output);print('LOCKED '+str(args.output))
    else:run(args.lock,args.output)


if __name__=='__main__':main()
