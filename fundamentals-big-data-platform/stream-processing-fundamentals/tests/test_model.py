import unittest
from app.model import assignments,late,sample
class WindowsTest(unittest.TestCase):
    def test_windows(self):
        self.assertEqual(assignments(12,4),[('tumbling',10,20),('sliding',5,15),('sliding',10,20),('count',4,7)])
    def test_lateness(self):
        self.assertFalse(late(9,12));self.assertTrue(late(2,22));self.assertFalse(late(17,22))
    def test_trace(self):
        high=None;accepted=0
        for ts,_ in sample():
            if not late(ts,high):accepted+=1;high=max(ts,high) if high is not None else ts
        self.assertEqual((accepted,high),(7,32))

    def test_batch_and_stream_demo(self):
        from app.model import batch_and_tumbling_totals
        events=[]; windows={}; high=None; accepted=0
        for ts,amount in sample():
            is_late=late(ts,high)
            events.append({'amount_cents':amount,'late':is_late})
            if is_late: continue
            accepted+=1; high=max(ts,high) if high is not None else ts
            for kind,start,end in assignments(ts,accepted):
                w=windows.setdefault((kind,start),{'kind':kind,'orders':0,'revenue_cents':0})
                w['orders']+=1; w['revenue_cents']+=amount
        self.assertEqual(batch_and_tumbling_totals(events,windows.values()),((7,14000),(7,14000)))
