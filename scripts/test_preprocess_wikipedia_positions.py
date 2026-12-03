import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import numpy as np
from preprocess_wikipedia_positions import aggregate, position_masks


class PositionTests(unittest.TestCase):
    def test_aggregate(self):
        u, v, c = aggregate(np.array([1, 0, 1]), np.array([2, 1, 2]), np.array([7, 5, 3]), 3)
        self.assertEqual(list(zip(u, v, c)), [(0, 1, 5), (1, 2, 10)])

    def test_path_and_context(self):
        u, v = np.array([0, 1, 2, 0]), np.array([1, 2, 3, 4])
        core, keep = position_masks(u, v, 5)
        self.assertEqual(np.argwhere(core).tolist(), [[0, 0], [1, 1], [2, 2], [3, 3]])
        self.assertTrue(keep[1, 4])
        self.assertEqual(int(keep.sum()), 5)

    def test_cycle_is_valid_position_walk(self):
        core, keep = position_masks(np.array([0, 1]), np.array([1, 0]), 2)
        self.assertTrue(core.all())
        self.assertTrue(keep.all())

    def test_no_path(self):
        with self.assertRaises(ValueError):
            position_masks(np.array([0]), np.array([1]), 2)

    def test_full_export(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output = root / 'fixture.tsv.gz', root / 'output'
            with gzip.open(source, 'wt') as f:
                f.write('A\tB\tlink\t11\nA\tB\tlink\t12\nB\tC\tlink\t13\n'
                        'C\tD\tlink\t14\nA\tE\tlink\t15\nA\tA\tlink\t16\n'
                        'other-empty\tA\texternal\t17\nA\tD\tother\t18\n')
            command = [sys.executable, str(Path(__file__).with_name('preprocess_wikipedia_positions.py')),
                       '--input', str(source), '--output', str(output)]
            subprocess.run(command, check=True, capture_output=True, text=True)
            audit = json.loads((output / 'audit.json').read_text())
            self.assertEqual(audit['layer_sizes'], [1, 2, 1, 1])
            self.assertEqual(audit['edges'], 4)
            self.assertEqual(audit['core_nodes'], 4)
            self.assertEqual(audit['raw_clicks']['accepted_link'], 65)
            self.assertEqual(audit['duplicate_link_records_aggregated'], 1)
            self.assertTrue(json.loads((output / 'validation.json').read_text())['passed'])
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)


if __name__ == '__main__':
    unittest.main()
