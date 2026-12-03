import math
import unittest
from collections import Counter

from generate_cfd_hnsn_injections import GROUP_COUNTS, make_pattern, specifications


class HNSNInjectionTests(unittest.TestCase):
    def test_grid_and_ids(self):
        specs = list(specifications())
        self.assertEqual(Counter(s['group'] for s in specs), GROUP_COUNTS)
        self.assertEqual(len({s['case_id'] for s in specs}), 1006)

    def test_every_pattern_topology_weights_and_repeatability(self):
        for spec in specifications():
            p = make_pattern(spec, 20261103, 211465.5)
            self.assertEqual(p, make_pattern(spec, 20261103, 211465.5))
            u, k, w = p['pattern_sizes']
            if p['group'] == 'single_target':
                self.assertEqual((u, w), (1, 1))
            else:
                self.assertEqual(k, 1)
                self.assertTrue(1 <= u <= 6 and 1 <= w <= 6)
            edges = p['local_weighted_edges']
            self.assertEqual(len(edges), u * k + k * w)
            self.assertEqual(len(set((l, a, b) for l, a, b, _ in edges)), len(edges))
            for v, weight in enumerate(p['middle_weights']):
                self.assertTrue(0 < weight <= 1)
                incoming = math.fsum(a for l, _, j, a in edges if l == 0 and j == v)
                outgoing = math.fsum(a for l, i, _, a in edges if l == 1 and i == v)
                self.assertAlmostEqual(incoming, 211465.5)
                self.assertAlmostEqual(outgoing / incoming, weight)


if __name__ == '__main__':
    unittest.main()
