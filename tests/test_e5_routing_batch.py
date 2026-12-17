"""Receipt phòng chỉ sinh sau xác nhận cụ thể, không sửa state/nhãn đã có."""
import json
import unittest

import test_e5_coverage_packet as fixtures
import e5_coverage_review_core as core
import e5_routing_batch as batch


class RoutingBatchTests(unittest.TestCase):
    setUp=fixtures.CoveragePacketTests.setUp
    tearDown=fixtures.CoveragePacketTests.tearDown
    run_build=fixtures.CoveragePacketTests.run_build

    def test_explicit_approval_receipt_keeps_review_state_unchanged(self):
        config=self.root/'config/units.json';config.parent.mkdir()
        config.write_text(json.dumps(dict(confirmed=True,units=[dict(unit_id='KT',unit_name='SYNTHETIC',
            authority_source='SYNTHETIC FUNCTION',source_sha256='synthetic',valid_from='2026-01-01',valid_to=None)])),encoding='utf-8')
        self.run_build();session=core.Session(self.output,self.spec_path,self.root);session.open()
        key=next(iter(session.rows))
        try:session.save(session.make_edit(key,session.row(key)['fields']),'SYNTHETIC','Đã rà fixture.',True)
        finally:session.close()
        state_hash=core.packet.sha(session.state_path)
        spec=self.src/'routing.json';spec.write_text(json.dumps(dict(proposals=[dict(task_id=key,proposed_unit='KT',rationale='Fixture tổng hợp.')])),encoding='utf-8')
        folder=self.root/'data/annotations/e5_routing_packets/test'
        batch.prepare(spec,folder,session);fingerprint=batch.sha(folder/'packet_manifest.json')
        with self.assertRaises(ValueError):batch.accept(folder,fingerprint,'SYNTHETIC','',session)
        self.assertFalse((folder/'acceptances').exists())
        receipt=batch.accept(folder,fingerprint,'SYNTHETIC','Chấp nhận fixture tổng hợp.',session)
        result=json.loads(receipt.read_text(encoding='utf-8'))
        self.assertTrue(result['approved']);self.assertTrue(result['routing_decisions'][0]['human_confirmed'])
        self.assertFalse(result['original_review_state_modified'])
        self.assertEqual(core.packet.sha(session.state_path),state_hash)


if __name__=='__main__':unittest.main()
