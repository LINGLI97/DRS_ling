from decimal import Decimal
import unittest
from preprocess_cfd_hnsn import paper_weights


class PaperWeights(unittest.TestCase):
    def test_formula_and_no_clipping(self):
        data = dict(nodes={(0, 'x'), (1, 'a'), (2, 'y')}, weights={},
                    inflow={'a': Decimal('10')}, outflow={'a': Decimal('30')})
        paper_weights(data, {'a': {'before': Decimal('5')}})
        self.assertEqual(data['weights'][(1, 'a')], 2)
        self.assertEqual(data['weights'][(0, 'x')], 0)

    def test_nonpositive_denominator_rejected(self):
        data = dict(nodes={(1, 'a')}, weights={}, inflow={'a': Decimal('10')}, outflow={'a': Decimal('30')})
        with self.assertRaises(ValueError):
            paper_weights(data, {'a': {'before': Decimal('-10')}})

    def test_undefined_nonselectable_context_is_neutral(self):
        data = dict(nodes={(1, 'a')}, core=set(), weights={},
                    inflow={'a': Decimal('0')}, outflow={'a': Decimal('30')})
        paper_weights(data, {'a': {'before': Decimal('0')}})
        self.assertEqual(data['weights'][(1, 'a')], 0)
