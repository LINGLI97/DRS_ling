import importlib.util
from pathlib import Path
import tempfile
import unittest
import json

spec=importlib.util.spec_from_file_location('bench',Path(__file__).with_name('fullgraph_12h.py'))
bench=importlib.util.module_from_spec(spec);spec.loader.exec_module(bench)


class Checks(unittest.TestCase):
    def test_validation(self):
        with tempfile.TemporaryDirectory() as d:
            graph=Path(d)/'graph';out=Path(d)/'out'
            graph.write_text('-1\n3\n1\n1\n1\n2\n1\n2\n3\n0 0 0\n1 0 0\n')
            out.write_text('ObjectiveValue: 2\nTimeElapsed: 1\nCompletedBeforeMaxTime: 1\nNrNodes:3\n0 0\n1 0\n2 0\n')
            self.assertTrue(bench.validate(graph,out)['validation_passed'])
            out.write_text('ObjectiveValue: 1\nTimeElapsed: 1\nCompletedBeforeMaxTime: 1\nNrNodes:1\n1 0\n')
            self.assertFalse(bench.validate(graph,out)['validation_passed'])
    def test_redaction(self):
        self.assertNotIn('private',bench.sanitized('WLSSECRET=private\nAcademic license private\nNDRS_PHASE build_end 1 2'))
        self.assertIn('NDRS_PHASE',bench.sanitized('NDRS_PHASE build_end 1 2'))

    def test_wall_timeout(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);binary=root/'slow';graph=root/'graph'
            binary.write_text('#!/bin/sh\necho "NDRS_PHASE build_start 0 1"\nsleep 5\n')
            binary.chmod(0o700);graph.write_text('-1\n')
            case=dict(key='test',dataset='test',method='DPA',threads=1,binary=str(binary),
                      binary_sha256=bench.digest(binary))
            manifest=dict(datasets={'test':dict(path=str(graph),sha256=bench.digest(graph),memory_gib=1)},
                          wall_seconds=0.1,license='/nonexistent',sdk=str(root))
            bench.execute(root,manifest,case)
            result=json.loads((root/'results/test/result.json').read_text())
            self.assertEqual(result['status'],'wall_timeout')
            self.assertLess(result['wall_seconds'],2)
            self.assertIsNone(result['build_seconds'])
            self.assertFalse(result['validation_passed'])


if __name__=='__main__':unittest.main()
