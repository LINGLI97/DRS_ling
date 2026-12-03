import unittest
from preprocess_cfd_accounts import aggregate


def row(t, middle, bank, account, op, amount='10', balance='100'):
    return dict(trans_id=str(t),account_id=str(middle),bank=bank,account=str(account),
                operation=op,amount=amount,balance=balance)


class AccountAggregationTest(unittest.TestCase):
    def test_bank_identity_repeated_edges_and_reference_weights(self):
        rows=[row(1,1,'AB',7,'PREVOD Z UCTU'),
              row(2,1,'AB',7,'PREVOD Z UCTU','20'),
              row(3,1,'CD',7,'PREVOD NA UCET','30'),
              row(4,2,'AB',7,'PREVOD Z UCTU'),
              row(5,2,'EF',7,'PREVOD NA UCET','40'),
              row(6,3,'AB',7,'PREVOD Z UCTU'),
              row(7,2,'','', 'PREVOD Z UCTU')]
        pairs,w,_,_,skipped=aggregate(rows)
        self.assertEqual(set(w),{'1','2'})
        self.assertEqual(w,{'1':.25,'2':.4})
        self.assertEqual(pairs[(0,('AB','7'),'1')][0],2)
        self.assertEqual(str(pairs[(0,('AB','7'),'1')][1]),'30')
        self.assertIn((0,('AB','7'),'2'),pairs)
        self.assertIn((1,'1',('CD','7')),pairs)
        self.assertIn((1,'2',('EF','7')),pairs)
        self.assertEqual(skipped,['7'])


if __name__=='__main__': unittest.main()
