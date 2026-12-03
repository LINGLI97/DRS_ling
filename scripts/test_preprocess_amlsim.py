import csv
from pathlib import Path
import tempfile
import unittest
from preprocess_amlsim import construct


class AMLSimPreprocessingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.accounts = self.root/'accounts.csv'
        self.transactions = self.root/'tx.csv'
        self.accounts.write_text('ACCOUNT_ID,INIT_BALANCE,IS_SAR,BANK_ID\n'+
                                 ''.join(f'{i},100,{str(i==1).lower()},bank\n' for i in range(5)))
        # Full path 0 -> 1 -> 2 -> 3 plus unselected neighbor 4 of 1.
        self.rows = [(0,0,1,10),(1,4,1,5),(2,0,1,10),(3,1,2,10),(6,2,3,10)]
        self.write_transactions()

    def tearDown(self):
        self.temp.cleanup()

    def write_transactions(self):
        balances = [100]*5
        with self.transactions.open('w',newline='') as f:
            w = csv.writer(f)
            w.writerow('step,type,amount,nameOrig,oldbalanceOrig,newbalanceOrig,nameDest,oldbalanceDest,newbalanceDest,isSAR,alertID'.split(','))
            for t,u,v,amount in self.rows:
                before_u,before_v = balances[u],balances[v]
                balances[u] -= amount; balances[v] += amount
                w.writerow([t,'TRANSFER',amount,u,before_u,balances[u],v,before_v,balances[v],0,-1])

    def test_weights_windows_and_aggregation(self):
        a,e,l,w,adj,core,audit = construct(self.accounts,self.transactions,9)
        self.assertEqual(e[0,'0','1']['count'],2)
        self.assertAlmostEqual(w[0,'0'],.2)
        self.assertAlmostEqual(w[1,'1'],10/125)
        self.assertEqual(w[3,'3'],0)
        self.assertEqual(len(core),5)
        self.assertEqual(audit['counts']['balance_violations'],0)
        self.assertTrue(all(adj.values()))

    def test_non_core_neighbors_not_deleted(self):
        self.rows.append((7,2,4,1)); self.write_transactions()
        # Add source 4 -> 0 in window 2; (2,4) is not reachable from layer 0.
        self.rows.append((8,4,0,1)); self.write_transactions()
        a,e,l,w,adj,core,audit = construct(self.accounts,self.transactions,9)
        self.assertIn((2,'4'),adj)
        self.assertNotIn((2,'4'),core)
        self.assertIn((2,'4','0'),e)

    def test_invalid_initial_balance_rejected(self):
        self.accounts.write_text(self.accounts.read_text().replace('0,100,','0,0,'))
        with self.assertRaises(ValueError):
            construct(self.accounts,self.transactions,9)

    def test_balance_violation_rejected(self):
        data = self.transactions.read_text().replace('0,100,90,1,','0,100,0,1,',1)
        self.transactions.write_text(data)
        with self.assertRaisesRegex(ValueError,'balance audit failed'):
            construct(self.accounts,self.transactions,9)


if __name__ == '__main__':
    unittest.main()
