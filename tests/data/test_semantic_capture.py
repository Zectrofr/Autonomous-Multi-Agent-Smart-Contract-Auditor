"""Controlled semantic producer fixtures; no scanner, compilation or labels."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from auditor.finding_records import canonical, digest, identity
from auditor.semantic_capture import capture, write_sidecar


class SemanticCaptureTests(unittest.TestCase):
    def setUp(self):
        raw = b'contract C { function f() public {} }'
        source = dict(files=[dict(path='c.sol',sha256=digest(raw),size=len(raw))])
        sid = identity('source',source)
        build = dict(source_id=sid,compiler_sha256=digest(b'compiler'),compiler_version='0.4.24+commit.6ae8fb59',
                     distribution_version='0.4.24+commit.e67f0147',settings=dict(evm_selection='compiler-default',effective_evm=None))
        bid=identity('build',build)
        value=dict(source_id=sid,build_id=bid,scanner='fixture',observation={'fixture':True})
        fid=identity('finding',value)
        finding=dict(schema_version='0.1.0-proposal',finding_id=fid,source_id=sid,build_id=bid,category='fixture',
            location=dict(path='c.sol',function='f()',start_line=1,end_line=1),
            scanner=[dict(name='fixture',version='1',rule_id='fixture',raw_record_ref='raw.json#/results/detectors/0')])
        snapshot=dict(format_version=1,source_id=sid,build_id=bid,
            producer=dict(name='controlled-fixture',version='1',implementation_sha256='a'*64),
            nodes=[dict(id='a',kind='statement',function='f()',path='c.sol',start=0,length=1),
                   dict(id='b',kind='statement',function='f()',path='c.sol',start=1,length=1)],
            edges=[dict(source='a',target='b',kind=k,evidence='fixture relationship') for k in ['control_flow','data_dependency','internal_call']],
            anchors={fid:['a']},limitations=dict(unresolved_calls=False,delegatecalls=False,storage_aliasing=False,truncated=False))
        self.inputs=dict(source=source,build=build,source_bytes={'c.sol':raw},compiler_bytes=b'compiler',findings=[finding],
            finding_identity_inputs={fid:value},detector_record={'success':True,'results':{'detectors':[]}},snapshot=snapshot)

    def test_deterministic_and_preserves_input_and_unknown_review(self):
        original=copy.deepcopy(self.inputs)
        a=capture(**self.inputs)
        self.assertEqual(canonical(a),canonical(capture(**self.inputs)))
        self.assertEqual(original,self.inputs)
        self.assertEqual(a['status'],'CAPTURED')
        self.assertEqual(a['review_status'],'UNREVIEWED')
        self.assertFalse(a['training_eligible'])
        self.assertIsNone(a['reviewer_id'])
        self.assertEqual(len(a['semantic_graph']['edges']),3)

    def test_distribution_runtime_and_unknown_evm_preserved(self):
        a=capture(**self.inputs)
        self.assertNotEqual(a['compiler_runtime_version'],a['build_identity']['distribution_version'])
        self.assertIsNone(a['build_identity']['settings']['effective_evm'])

    def test_provenance_mismatches(self):
        for key,value in [('compiler_bytes',b'changed'),('source_bytes',{'c.sol':b'changed'})]:
            args=dict(self.inputs,**{key:value})
            with self.subTest(key=key),self.assertRaises(ValueError): capture(**args)
        self.inputs['snapshot']['build_id']='wrong'
        with self.assertRaises(ValueError): capture(**self.inputs)

    def test_missing_semantics_and_fields(self):
        self.assertIn('SEMANTIC_PRODUCER_UNAVAILABLE',capture(**dict(self.inputs,snapshot=None))['reasons'])
        del self.inputs['snapshot']['edges']
        self.assertIn('SEMANTIC_FIELDS_MISSING',capture(**self.inputs)['reasons'])

    def test_unsupported_and_incomplete(self):
        self.inputs['snapshot']['edges'][0]['kind']='textual_order'
        self.assertEqual(capture(**self.inputs)['status'],'UNAVAILABLE')
        self.inputs['snapshot']['limitations']['delegatecalls']=True
        self.assertIn('INCOMPLETE_SEMANTICS',capture(**self.inputs)['reasons'])
        self.inputs['snapshot']['format_version']=99
        self.assertIn('UNSUPPORTED_SEMANTIC_FORMAT',capture(**self.inputs)['reasons'])

    def test_schema_edges_spans_and_flags(self):
        for mutate in [lambda s:s['nodes'][0].update(length=999),lambda s:s['edges'][0].update(target='missing'),
                       lambda s:s['limitations'].pop('truncated'),lambda s:s['nodes'].append(s['nodes'][0])]:
            args=copy.deepcopy(self.inputs);mutate(args['snapshot'])
            with self.assertRaises(ValueError): capture(**args)

    def test_missing_anchor_and_finding_identity(self):
        self.inputs['snapshot']['anchors']={}
        self.assertIn('FINDING_ANCHOR_UNAVAILABLE',capture(**self.inputs)['reasons'])
        self.inputs['finding_identity_inputs']={}
        with self.assertRaises(ValueError): capture(**self.inputs)

    def test_fresh_sidecar_and_detector_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            path,row=write_sidecar(tmp,'test-only',**self.inputs)
            self.assertEqual(json.loads((path/'detectors.json').read_bytes()),self.inputs['detector_record'])
            manifest=json.loads((path/'manifest.json').read_bytes())
            for name,h in manifest['files_sha256'].items(): self.assertEqual(digest((path/name).read_bytes()),h)
            with self.assertRaises(FileExistsError): write_sidecar(tmp,'test-only',**self.inputs)
            with self.assertRaises(ValueError): write_sidecar(tmp,'../escape',**self.inputs)

    def test_producer_reasons_are_validated_and_block_capture(self):
        self.inputs['snapshot']['unavailable_reasons']=['DATA_DEPENDENCY_EXPORT_UNAVAILABLE']
        self.assertEqual(capture(**self.inputs)['status'],'UNAVAILABLE')
        self.inputs['snapshot']['unavailable_reasons']=[None]
        with self.assertRaises(ValueError): capture(**self.inputs)
