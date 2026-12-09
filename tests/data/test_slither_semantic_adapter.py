"""Producer-shaped object fixtures based on the installed Slither API."""
import copy
import json
import tempfile
import unittest
from types import SimpleNamespace as Obj
import test_semantic_capture as fixtures
from auditor.finding_records import canonical
from auditor.slither_semantic_adapter import snapshot_from_slither, capture_from_slither


class SlitherAdapterTests(unittest.TestCase):
    def setUp(self):
        fixture=fixtures.SemanticCaptureTests();fixture.setUp();self.inputs=fixture.inputs
        del self.inputs['snapshot']
        self.fid=self.inputs['findings'][0]['finding_id']
        self.a=Obj(node_id=0,type=Obj(name='ENTRYPOINT'),source_mapping=Obj(filename=Obj(absolute='C:/fixture/c.sol'),start=0,length=1),sons=[],internal_calls=[])
        self.b=Obj(node_id=1,type=Obj(name='EXPRESSION'),source_mapping=Obj(filename=Obj(absolute='C:/fixture/c.sol'),start=1,length=1),sons=[],internal_calls=[])
        self.function=Obj(canonical_name='C.f()',nodes=[self.a,self.b],entry_point=self.a)
        self.a.sons=[self.b];self.b.internal_calls=[Obj(function=self.function)]
        self.model=Obj(source_code={'C:/fixture/c.sol':self.inputs['source_bytes']['c.sol'].decode()},contracts=[Obj(functions_and_modifiers_declared=[self.function])])
        self.options=dict(filenames={'C:/fixture/c.sol':'c.sol'},finding_spans={self.fid:('c.sol',1,1)},scanner_version='0.11.6')

    def snapshot(self):
        return snapshot_from_slither(self.model,source=self.inputs['source'],build=self.inputs['build'],source_bytes=self.inputs['source_bytes'],**self.options)

    def test_exposed_cfg_call_edges_and_no_invented_dependencies(self):
        s=self.snapshot()
        self.assertEqual({e['kind'] for e in s['edges']},{'control_flow','internal_call'})
        self.assertEqual(len(s['anchors'][self.fid]),1)
        self.assertIn('DATA_DEPENDENCY_EXPORT_UNAVAILABLE',s['unavailable_reasons'])

    def test_deterministic_order(self):
        before=canonical(self.snapshot());self.function.nodes.reverse()
        self.assertEqual(before,canonical(self.snapshot()))

    def test_source_tampering_and_unsupported_version(self):
        self.model.source_code['C:/fixture/c.sol']='changed'
        with self.assertRaises(ValueError): self.snapshot()
        self.options['scanner_version']='other'
        with self.assertRaises(ValueError): self.snapshot()

    def test_missing_and_ambiguous_anchors(self):
        self.options['finding_spans'][self.fid]=('c.sol',2,1)
        self.assertEqual(self.snapshot()['anchors'][self.fid],[])
        self.b.source_mapping.start=0
        self.options['finding_spans'][self.fid]=('c.sol',0,1)
        self.assertEqual(self.snapshot()['anchors'][self.fid],[])

    def test_missing_call_target_and_span(self):
        self.b.internal_calls=[Obj(function=None)]
        self.assertIn('INTERNAL_CALL_TARGET_UNAVAILABLE',self.snapshot()['unavailable_reasons'])
        self.b.source_mapping.length=0
        self.assertIn('NODE_SOURCE_MAPPING_UNAVAILABLE',self.snapshot()['unavailable_reasons'])

    def test_capture_is_blocked_and_detectors_unchanged(self):
        original=copy.deepcopy(self.inputs['detector_record'])
        with tempfile.TemporaryDirectory() as root:
            path,row=capture_from_slither(self.model,root,'fixture',**self.options,**self.inputs)
            self.assertEqual(row['status'],'UNAVAILABLE')
            self.assertIn('DATA_DEPENDENCY_EXPORT_UNAVAILABLE',row['reasons'])
            self.assertEqual(row['review_status'],'UNREVIEWED')
            self.assertFalse(row['training_eligible'])
            self.assertEqual(json.loads((path/'detectors.json').read_bytes()),original)
            self.assertEqual(self.inputs['detector_record'],original)

    def test_provenance_mismatch_refused(self):
        self.inputs['compiler_bytes']=b'wrong'
        with tempfile.TemporaryDirectory() as root,self.assertRaises(ValueError):
            capture_from_slither(self.model,root,'fixture',**self.options,**self.inputs)
