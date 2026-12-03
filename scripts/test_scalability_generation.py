import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
BIN=ROOT/'build/bin/generate_scalability_graph'


class GenerationTests(unittest.TestCase):
    def run_graph(self,path,n=101,layers=4,degree=8,seed=42):
        return subprocess.run([str(BIN),str(n),str(layers),str(degree),str(seed),str(path),'1024'],
                              text=True,capture_output=True)

    def validate(self,path,n,layers,degree):
        tokens=iter(path.read_text().split())
        next(tokens)
        self.assertEqual(int(next(tokens)),layers)
        sizes=[int(next(tokens)) for _ in range(layers)]
        self.assertEqual(sum(sizes),n)
        m=int(next(tokens))
        self.assertEqual(m,int(n*degree/2+.5))
        for _ in range(n):self.assertTrue(1<=int(next(tokens))<=1024)
        edges=set();indeg=[[0]*s for s in sizes];outdeg=[[0]*s for s in sizes]
        for _ in range(m):
            layer,u,v=(int(next(tokens)) for _ in range(3))
            self.assertTrue(0<=layer<layers-1)
            self.assertTrue(0<=u<sizes[layer] and 0<=v<sizes[layer+1])
            edges.add((layer,u,v));outdeg[layer][u]+=1;indeg[layer+1][v]+=1
        self.assertEqual(len(edges),m)
        self.assertEqual(list(tokens),[])
        # In a layered DAG these two conditions imply every node is on a full path.
        self.assertTrue(all(all(x>0 for x in row) for row in outdeg[:-1]))
        self.assertTrue(all(all(x>0 for x in row) for row in indeg[1:]))

    def test_shapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i,(n,l,d) in enumerate([(101,4,8),(100,3,4),(100,8,4),(8,8,1.75),
                                      (2,2,1),(10,2,5),(1200,6,64),(103,2,4)]):
                p=Path(tmp)/f'{i}.txt'
                r=self.run_graph(p,n,l,d)
                self.assertEqual(r.returncode,0,r.stderr)
                self.validate(p,n,l,d)
                checked=subprocess.run([str(ROOT/'build/bin/validate_streamed_graph'),str(p)],capture_output=True,text=True)
                self.assertEqual(checked.returncode,0,checked.stderr)

    def test_seeds_and_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths=[Path(tmp)/f'{i}.txt' for i in range(3)]
            for p,s in zip(paths,[42,42,43]):self.assertEqual(self.run_graph(p,seed=s).returncode,0)
            self.assertEqual(paths[0].read_bytes(),paths[1].read_bytes())
            self.assertNotEqual(paths[0].read_bytes(),paths[2].read_bytes())
            before=paths[0].read_bytes()
            self.assertNotEqual(self.run_graph(paths[0]).returncode,0)
            self.assertEqual(paths[0].read_bytes(),before)

    def test_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            for n,l,d in [(1,4,8),(10,1,8),(10,4,.1),(10,4,100),(100,4,float('nan'))]:
                p=Path(tmp)/'bad.txt'
                self.assertNotEqual(self.run_graph(p,n,l,d).returncode,0)
                self.assertFalse(p.exists())

    def test_plan(self):
        spec=importlib.util.spec_from_file_location('grid',ROOT/'scripts/scalability_grid.py')
        grid=importlib.util.module_from_spec(spec);spec.loader.exec_module(grid)
        plan=grid.plan()
        self.assertEqual(plan['levels']['nodes'],[200_000,400_000,600_000,800_000,1_000_000])
        self.assertTrue(all(len(values)==5 for values in plan['levels'].values()))
        self.assertEqual(len(plan['graphs']),13)
        self.assertEqual(plan['replicates'],1)
        points=[p for p in plan['points'] if p['dimension']=='threads']
        self.assertEqual(len(points),5)
        for size in grid.THREAD_SIZES:
            group=[p for p in points if p['nodes']==size]
            self.assertEqual(len(group),5)
            self.assertTrue(all(p['graphs']==group[0]['graphs'] for p in group))
        for p in plan['points']:
            for key in p['graphs']:
                cfg=plan['graphs'][key]
                self.assertEqual(cfg['layers'],p['value'] if p['dimension']=='layers' else 4)
                self.assertEqual(cfg['nodes'],p['nodes'])
                expected_edges=p['value'] if p['dimension']=='edges' else 6_000_000
                self.assertEqual(cfg['edges'],expected_edges)

    def test_explicit_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'edges.txt'
            r=subprocess.run([str(BIN),'101','4','404','42',str(p),'1024','--edges'],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            self.validate(p,101,4,8)
            with p.open() as f:
                self.assertEqual(int(next(f)),-1)
                self.assertEqual(int(next(f)),4)
                self.assertEqual([int(next(f)) for _ in range(4)],[26,25,25,25])
                self.assertEqual(int(next(f)),404)
                self.assertTrue(all(1<=float(next(f))<=1024 for _ in range(101)))
                self.assertEqual(sum(bool(s.strip()) for s in f),404)


if __name__=='__main__':unittest.main()
