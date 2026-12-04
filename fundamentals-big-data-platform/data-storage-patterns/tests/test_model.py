import unittest
from app.model import generate,transform
class StorageTest(unittest.TestCase):
    def test_quality(self):
        rows,q=transform(generate(10));self.assertEqual(len(rows),10)
        self.assertEqual(q,{'accepted':10,'invalid':1,'duplicate':1,'non_order':1})
    def test_rebuild(self):
        self.assertEqual(transform(generate(10)),transform(generate(10)))

    def test_quick_demo_snapshot(self):
        records=list(generate(6)); rows,quality=transform(records)
        self.assertEqual(len(records),9)
        self.assertEqual(len(rows),6)
        self.assertEqual(quality,{'accepted':6,'invalid':1,'duplicate':1,'non_order':1})
