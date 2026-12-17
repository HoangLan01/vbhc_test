"""Reference mới chỉ đổi23 phòng đã được chấp nhận, không tự chốt coverage/gold cũ."""
import json
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))

import e5_pipeline as pipeline
from e5_reference_finalize import apply_routing


class ReferenceFinalizeTests(unittest.TestCase):
    def test_approved_routing_changes_only_pending_room_and_keeps_ids_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);base=root/'data/annotations/e5_references/base';base.mkdir(parents=True)
            config=root/'config/units.json';config.parent.mkdir();pipeline.write(config,dict(units=[dict(unit_id='KT',source_sha256='SYNTHETIC')]))
            rows=[dict(task_id='OLD',document_id='D',task_text='old fixture',commune_relevance='1',gold_unit='VP',routing_status='assigned',routing_human_confirmed=True),
                  dict(task_id='NEW',document_id='D',task_text='new fixture',commune_relevance='1',gold_unit='',routing_status='pending',routing_human_confirmed=False)]
            pipeline.write(base/'tasks_REVIEWED_REFERENCE.json',rows)
            pipeline.write(base/'reference_manifest.json',dict(source_hashes={'config/units.json':pipeline.sha(config)},
                tasks_sha256=pipeline.sha(base/'tasks_REVIEWED_REFERENCE.json'),source_review_state_sha256='SYNTHETIC_STATE',routing_pending=['NEW']))
            approval=root/'approval.json'
            receipt=dict(scope='EXPLICIT_HUMAN_BATCH_ROUTING_APPROVAL',approved=True,approved_by='SYNTHETIC',confirmation='Chấp nhận fixture.',
                confirmation_kind='synthetic_fixture_only',source_review_state_sha256='SYNTHETIC_STATE',catalog_sha256=pipeline.sha(config),
                routing_decisions=[dict(task_id='NEW',proposed_unit='KT',human_confirmed=True,source_sha256='SYNTHETIC',
                    rationale='Fixture.',authority_source='Fixture.',routing_as_of='2026-12-15')])
            pipeline.write(approval,receipt);output=base.parent/'approved_routes'
            result=apply_routing(base,approval,output,root)
            merged=json.loads((output/'tasks_REVIEWED_REFERENCE.json').read_text(encoding='utf-8'))
            self.assertEqual(merged[0],rows[0]);self.assertEqual(merged[1]['task_text'],rows[1]['task_text'])
            self.assertEqual(merged[1]['task_id'],'NEW');self.assertEqual(merged[1]['gold_unit'],'KT')
            self.assertFalse(result['full_document_coverage_approved'])
            self.assertEqual(json.loads((base/'tasks_REVIEWED_REFERENCE.json').read_text(encoding='utf-8')),rows)
            with self.assertRaises(ValueError):apply_routing(base,approval,output,root)


if __name__=='__main__':unittest.main()
