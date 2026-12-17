"""Fixture không nhạy cảm cho raw parsing, input whitelist và matching đủ inventory."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'apps/govdoc/backend'))
import e5_pipeline as pipeline
import e5_matching as matching


def task(key,text,doc='D',scope='1'):
    return dict(task_id=key,document_id=doc,task_text=text,commune_relevance=scope,evidence={},
        source_actor='',deadline_raw='',deadline_iso='',deadline_type='',deliverable='',routing_status='assigned',gold_unit='KT')


class PipelineTests(unittest.TestCase):
    def test_raw_parser_reextracts_native_and_OCR_without_reading_a_gold_file(self):
        import pymupdf
        with tempfile.TemporaryDirectory() as tmp:
            pdf=pymupdf.open();page=pdf.new_page();page.insert_text((50,60),'SYNTHETIC local document with enough native characters for extraction.')
            pdf.new_page();path=Path(tmp)/'source.pdf';pdf.save(path);pdf.close()
            with patch('workflow.ocr_page',return_value='SYNTHETIC OCR text from second page') as ocr:
                segments,pages=pipeline.parse_pdf(path,'D')
            self.assertEqual(len(pages),2);self.assertEqual(ocr.call_count,1)
            self.assertEqual(pages[0]['method'],'native');self.assertEqual(pages[1]['method'],'ocr')
            self.assertTrue(all(s['segment_id'].startswith('E5RAW_') for s in segments))
            self.assertEqual(len(segments),2)

    def test_candidate_offsets_cover_tail_and_extraction_input_is_label_free(self):
        segment=dict(document_id='D',segment_id='S',source_location='page:1/block:1',segment_text='one two three four; five six seven')
        detector=SimpleNamespace(tokenizer=lambda text:{'input_ids':text.split()},manifest={'max_length':3})
        with patch('ai_runtime.segment_words',side_effect=lambda text:text):
            pieces=pipeline.detection_pieces([segment],detector)
        self.assertTrue(any(p['text'].endswith('seven') for p in pieces))
        for p in pieces:
            self.assertEqual(segment['segment_text'][p['start']:p['end']],p['text'])
            item=pipeline.extraction_input(p,'P')
            changed=dict(p,gold_unit='SECRET',source_actor='SECRET',deadline_raw='SECRET')
            self.assertEqual(item,pipeline.extraction_input(changed,'P'))
            self.assertNotIn('gold_unit',item)

    def test_matching_is_one_to_one_preserves_FN_FP_and_excludes_outside_gold(self):
        gold=[task('G1','alpha beta gamma'),task('G2','unmatched requirement'),task('G0','outside','D','0')]
        pred=[task('P1','alpha beta gamma'),task('P2','other record','X')]
        rows=matching.propose(gold,pred)
        matching.assert_inventory(gold,pred,rows)
        self.assertEqual(sum(r['kind']=='proposed_pair' for r in rows),1)
        self.assertEqual(sum(r['kind']=='proposed_FN' for r in rows),1)
        self.assertEqual(sum(r['kind']=='proposed_FP' for r in rows),1)
        self.assertTrue(all(not r['human_confirmed'] and not r['reviewer_id'] for r in rows))
        self.assertTrue(all(r['task_correct']=='' for r in rows))
        broken=rows+copy.deepcopy(rows[:1])
        with self.assertRaises(ValueError):matching.assert_inventory(gold,pred,broken)

    def test_matching_never_pairs_across_documents_or_fills_pending_gold_unit(self):
        gold=[task('G','shared text','A')];pred=[task('P','shared text','B')]
        rows=matching.propose(gold,pred)
        self.assertEqual({r['kind'] for r in rows},{'proposed_FN','proposed_FP'})
        g=task('G','shared text');g['routing_status']='pending';g['gold_unit']=''
        p=task('P','shared text');p['pred_unit']='';p['abstain']=True
        self.assertEqual(matching.propose([g],[p])[0]['proposed_flags']['unit_correct'],'')

    def test_hungarian_uses_global_assignment_and_rejects_duplicate_ids(self):
        gold=[task('A','a'),task('B','b')];pred=[task('X','x'),task('Y','y')]
        scores={('A','X'):.9,('A','Y'):.8,('B','X'):.85,('B','Y'):.3}
        with patch.object(matching,'similarity',side_effect=lambda g,p:scores[g['task_id'],p['task_id']]):
            rows=matching.propose(gold,pred)
        self.assertEqual({(r['gold_task_id'],r['pred_task_id']) for r in rows},{('A','Y'),('B','X')})
        with self.assertRaises(ValueError):matching.propose(gold,gold+gold)


if __name__=='__main__':unittest.main()
