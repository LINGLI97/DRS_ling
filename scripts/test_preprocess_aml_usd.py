import unittest
from preprocess_aml_usd import cents, layer_graph


class AMLTests(unittest.TestCase):
    def test_cents(self):
        self.assertEqual(cents('12.34'), 1234)
        self.assertIsNone(cents('0'))
        self.assertIsNone(cents('NaN'))
        with self.assertRaises(ValueError):
            cents('0.001')

    def test_context_and_received_amount(self):
        a, b, c, d, x = [(str(i), 'same_account_number') for i in range(5)]
        edges = {(a,b):[100,80,1,0],(b,c):[40,30,1,1],(c,d):[20,10,1,0],(a,x):[50,50,1,0]}
        nodes, depth, adj, core, keep, retained, incoming, outgoing, weights = layer_graph(edges)
        self.assertEqual(len(nodes),5)
        self.assertEqual(depth[d],3)
        self.assertNotIn(x,core)
        self.assertIn(x,keep)
        self.assertEqual(weights[b],.5)
        self.assertEqual(incoming[b],80)
        self.assertEqual(outgoing[b],40)
        self.assertEqual(retained,edges)

    def test_no_complete_path(self):
        with self.assertRaises(ValueError):
            layer_graph({(('a','1'),('b','1')):[1,1,1,0]})
