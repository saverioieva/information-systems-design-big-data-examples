import csv, tempfile, unittest
from pathlib import Path
from scripts.generate import generate
from scripts.sizing import storage_tb,nodes
class CoreTests(unittest.TestCase):
    def test_sizing(self):
        self.assertAlmostEqual(storage_tb(400,.6,3,.1,3,.25,.2),1597.2)
        self.assertEqual(nodes(1597.2,10,4),40)
    def test_data(self):
        with tempfile.TemporaryDirectory() as t:
            a=generate(t,101); records=[]
            for p in (Path(t)/'orders').glob('*.csv'):
                with p.open() as f:records.extend(csv.DictReader(f))
            self.assertEqual(len(records),101);self.assertEqual(len({r['order_id'] for r in records}),101)
            self.assertEqual(sum(int(r['amount_cents']) for r in records if r['status']=='DELIVERED'),a['delivered_revenue_cents'])
            self.assertEqual(a,generate(t,101))
    def test_invalid(self):
        with self.assertRaises(ValueError):storage_tb(400,.6,3,.1,3,.25,1)
if __name__=='__main__':unittest.main()
