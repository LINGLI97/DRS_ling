import math
import json
from pathlib import Path
import pickle
import subprocess
import sys
import tempfile
import unittest
import networkx as nx
import numpy as np
from preprocess_xblock_temporal import build, weight


class TemporalTests(unittest.TestCase):
    def test_weight(self):
        self.assertEqual(weight(0,10),0)
        self.assertAlmostEqual(weight(2,4), math.log1p(2)/2)

    def test_chronological_path_and_context(self):
        u=np.array([0,0,1,1,2,2]); v=np.array([1,4,2,2,3,3])
        result=build(u,v,np.array([2.,3.,1.,1.,1.,1.]),np.array([1,2,3,4,5,6]),5)
        cuts,windows,edges,sums,counts,ranges,inc,out,weights,core,keep=result
        self.assertEqual(cuts,[3,5])
        self.assertEqual([len(a) for a,b in edges],[2,1,1])
        self.assertEqual(np.argwhere(core).tolist(),[[0,0],[1,1],[2,2],[3,3]])
        self.assertTrue(keep[1,4])
        self.assertAlmostEqual(weights[1,1],math.log1p(2))
        self.assertEqual(int(counts[1][0]),2)

    def test_reject_degenerate_time(self):
        with self.assertRaises(ValueError):
            build(np.array([0,1,2]),np.array([1,2,3]),np.ones(3),np.ones(3,dtype=int),4)

    def test_full_export(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            graph = nx.MultiDiGraph()
            addresses = [f'0x{i:040x}' for i in range(5)]
            for address in addresses: graph.add_node(address, isp=0)
            for i,(u,v,amount) in enumerate([(0,1,2.),(0,4,3.),(1,2,1.),(1,2,1.),(2,3,1.),(2,3,1.)]):
                graph.add_edge(addresses[u],addresses[v],amount=amount,timestamp=1500000000+i)
            graph.add_edge(addresses[0],addresses[1],amount=0.,timestamp=1500000000)
            graph.add_edge(addresses[0],addresses[0],amount=1.,timestamp=1500000000)
            source, output = root/'fixture.pkl', root/'output'
            with source.open('wb') as f: pickle.dump(graph,f)
            cmd=[sys.executable,str(Path(__file__).with_name('preprocess_xblock_temporal.py')),
                 '--input',str(source),'--output',str(output)]
            subprocess.run(cmd,check=True,capture_output=True)
            audit=json.loads((output/'audit.json').read_text())
            self.assertEqual(audit['layer_sizes'],[1,2,1,1])
            self.assertEqual(audit['edges'],4)
            self.assertEqual(audit['retained_transactions'],6)
            self.assertTrue(json.loads((output/'validation.json').read_text())['passed'])
            self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)


if __name__ == '__main__':
    unittest.main()
