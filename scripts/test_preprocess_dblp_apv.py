import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from preprocess_dblp_apv import parse,clean


class APVTests(unittest.TestCase):
    def test_incomplete_author_rejects_paper(self):
        self.assertEqual(parse(dict(authors=[dict(id='a'),dict(name='B')],venue='V',n_citation=1))[1],
                         'incomplete_author_ids')

    def test_zero_vs_missing(self):
        base=dict(authors=[dict(id='a')],venue='V')
        self.assertIsNone(parse(dict(base,n_citation=0))[1])
        self.assertEqual(parse(base)[1],'missing_citations')

    def test_normalization(self):
        self.assertEqual(clean(' A\t B  '),'A B')
        data,error=parse(dict(authors=[dict(id='a'),dict(id='a')],venue='V',n_citation=2))
        self.assertEqual(data[3],1)

    def test_export_dedup_conflict(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/'test.jsonl';output=root/'output'
            base=dict(authors=[dict(id='a',name='Same'),dict(id='b',name='Same')],venue='Venue',n_citation=2)
            rows=[dict(base,id='p1'),dict(base,id='p1'),dict(base,id='p2'),dict(base,id='p2',n_citation=3),
                  dict(base,id='p3',n_citation=0),dict(base,id='p4',authors=[dict(name='Missing')])]
            source.write_text(''.join(json.dumps(r)+'\n' for r in rows))
            command=[sys.executable,str(Path(__file__).with_name('preprocess_dblp_apv.py')),'--input',str(source),'--output',str(output)]
            subprocess.run(command,check=True,capture_output=True)
            audit=json.loads((output/'audit.json').read_text())
            self.assertEqual(audit['layer_sizes'],[2,2,1])
            self.assertEqual(audit['edges'],6)
            self.assertEqual(audit['counters']['conflicting_paper_ids'],1)
            self.assertEqual(audit['zero_citation_papers'],1)
            self.assertTrue(json.loads((output/'validation.json').read_text())['passed'])
            self.assertNotEqual(subprocess.run(command,capture_output=True).returncode,0)


if __name__=='__main__':unittest.main()
