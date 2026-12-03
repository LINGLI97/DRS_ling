from pathlib import Path
import random
import tempfile
import unittest
from prepare_ndrs_samples import legacy,viable,draw,read_small,structural
from check_new_dataset_algorithms import check_output,sanitize,license_failure
import numpy as np


class CheckTests(unittest.TestCase):
    def fixture(self,root):
        p=Path(root)/'graph.txt'
        p.write_text('-1\n3\n2\n2\n2\n4\n0\n0\n2\n4\n0\n0\n0 0 0\n0 1 1\n1 0 0\n1 1 1\n')
        return p
    def test_sample_reproducibility_and_components(self):
        with tempfile.TemporaryDirectory() as root:
            p=self.fixture(root);ds=legacy.load_dataset(str(p));masks=viable(ds);roots=np.flatnonzero(masks[0])
            a=draw(ds,random.Random(7),masks,roots,4,True)
            self.assertEqual(a,draw(ds,random.Random(7),masks,roots,4,True))
            self.assertEqual(sum(map(len,a)),6)
            sizes,weights,adj,_=read_small(p)
            self.assertEqual(structural(sizes,weights,adj)['components'],2)
    def test_feasibility_and_objective_are_independent(self):
        with tempfile.TemporaryDirectory() as root:
            ds=legacy.load_dataset(str(self.fixture(root)));out=Path(root)/'solution.txt'
            out.write_text('ObjectiveValue: 1.33333333\nTimeElapsed: 0\nCompletedBeforeMaxTime: 1\nNrNodes:3\n0 1\n1 1\n2 1\n')
            self.assertTrue(check_output(out,ds)['reported_matches'])
            out.write_text('ObjectiveValue: 4\nTimeElapsed: 0\nCompletedBeforeMaxTime: 1\nNrNodes:1\n1 1\n')
            self.assertFalse(check_output(out,ds)['feasible'])
    def test_redaction(self):
        self.assertNotIn('private-example',sanitize('Set WLSSecret to private-example'))
    def test_license_classification(self):
        self.assertFalse(license_failure('[license parameter redacted]\nSet parameter Threads to value 4'))
        self.assertTrue(license_failure('Connection timed out (POST https://token.gurobi.com/api/v1/tokens)'))


if __name__=='__main__':unittest.main()
