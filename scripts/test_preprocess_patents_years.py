import unittest
from preprocess_patents_years import layer, prune


class PatentsTests(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual([layer(y) for y in (1962, 1963, 1974, 1975, 1984, 1985, 1994, 1995, 1999, 2000)],
                         [None, 0, 0, 1, 1, 2, 2, 3, 3, None])

    def test_context(self):
        edges = [{(1, 2), (1, 5), (8, 9)}, {(2, 3), (6, 3)}, {(3, 4)}]
        core, keep, final = prune(edges)
        self.assertEqual(core, {1, 2, 3, 4})
        self.assertEqual(keep, {1, 2, 3, 4, 5, 6})
        self.assertEqual(final[0], {(1, 2), (1, 5)})
        self.assertEqual(final[1], {(2, 3), (6, 3)})

    def test_no_path(self):
        with self.assertRaises(ValueError):
            prune([{(1, 2)}, {(5, 3)}, {(3, 4)}])


if __name__ == '__main__':
    unittest.main()
