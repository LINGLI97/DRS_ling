import csv
import itertools
import math
from pathlib import Path
import tempfile
import unittest

from preprocess_cfd_v2 import build, core_and_context, export


class CFDTests(unittest.TestCase):
    def fixture(self, root, rows):
        with (root / 'account.csv').open('w', newline='') as f:
            w = csv.writer(f, delimiter=';')
            w.writerow(['account_id'])
            w.writerows([[str(i)] for i in range(1, 5)])
        with (root / 'trans.csv').open('w', newline='') as f:
            w = csv.writer(f, delimiter=';')
            w.writerow(['trans_id', 'account_id', 'date', 'type', 'operation', 'amount', 'bank', 'account'])
            w.writerows(rows)

    def test_aggregation_context_and_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            self.fixture(p, [
                ['1', '1', '930101', 'PRIJEM', 'PREVOD Z UCTU', '10', 'AB', '001'],
                ['2', '1', '930101', 'PRIJEM', 'PREVOD Z UCTU', '10', 'AB', '001'],
                ['3', '1', '930102', 'VYDAJ', 'PREVOD NA UCET', '20', 'CD', '002'],
                # One-way account is a neighbor of a core external sender: retain it.
                ['4', '2', '930101', 'PRIJEM', 'PREVOD Z UCTU', '5', 'AB', '001'],
                # Disconnected one-way component has no candidate or relevant neighbor.
                ['5', '3', '930101', 'PRIJEM', 'PREVOD Z UCTU', '5', 'ZZ', '003'],
            ])
            d = build(p, 10)
            self.assertEqual(len(d['edges']), 4)
            self.assertEqual(len(d['kept_edges']), 3)
            self.assertIn((1, '2'), d['keep'] - d['core'])
            self.assertNotIn((1, '3'), d['keep'])
            self.assertAlmostEqual(d['weights'][(1, '1')], math.log(3))
            # All feasible sets keep exactly their original neighborhoods.
            def nb(s, edges):
                return {v for u, v in edges if u in s} | {u for u, v in edges if v in s}
            for size in range(1, len(d['core']) + 1):
                for chosen in itertools.combinations(d['core'], size):
                    s = set(chosen)
                    induced = {e for e in d['edges'] if set(e) <= s}
                    if core_and_context(s, induced)[0] == s:
                        self.assertEqual(nb(s, d['edges']), nb(s, d['kept_edges']))
            export(p, p / 'out', d)
            words = (p / 'out/graph_ndrs_local.txt').read_text().split()
            self.assertEqual(words[:6], ['-1', '3', '1', '2', '1', '3'])
            with self.assertRaises(FileExistsError):
                export(p, p / 'out', d)

    def test_repeated_id_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            row = ['1', '1', '930101', 'PRIJEM', 'PREVOD Z UCTU', '1', 'AB', '001']
            self.fixture(p, [row, row])
            with self.assertRaisesRegex(ValueError, 'repeated'):
                build(p)

    def test_no_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            self.fixture(p, [['1', '1', '930101', 'PRIJEM', 'PREVOD Z UCTU', '1', 'AB', '001']])
            with self.assertRaisesRegex(ValueError, 'No complete'):
                build(p)

    def test_missing_non_transfer_tail_is_audited(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            self.fixture(p, [
                ['1', '1', '930101', 'PRIJEM', 'PREVOD Z UCTU', '10', 'AB', '001'],
                ['2', '1', '930102', 'VYDAJ', 'PREVOD NA UCET', '10', 'CD', '002'],
                ['3', '1', '930103', 'VYDAJ', 'VYBER', '10'],
            ])
            d = build(p)
            self.assertEqual(d['counts']['excluded_non_transfer_with_missing_trailing_fields'], 1)
            self.assertEqual(d['counts']['excluded_non_transfer'], 1)

    def test_incomplete_transfer_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            self.fixture(p, [['1', '1', '930101', 'PRIJEM', 'PREVOD Z UCTU', '10']])
            with self.assertRaisesRegex(ValueError, 'Incomplete transfer'):
                build(p)


if __name__ == '__main__':
    unittest.main()
