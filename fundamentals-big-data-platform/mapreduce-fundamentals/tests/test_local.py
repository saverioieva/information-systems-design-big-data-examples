import os
import unittest
from app.local import execute, synthetic_documents, worker_counts
from app.wordcount import run


class LocalMapReduceTest(unittest.TestCase):
    def test_sequential_and_parallel_match_reference(self):
        docs = [{'name': 'a', 'content': 'Big data big.'},
                {'name': 'b', 'content': 'Data cloud'},
                {'name': 'c', 'content': '!?'}]
        for combiner in (False, True):
            ref = run(docs, combiner)
            for workers in (1, 2):
                with self.subTest(combiner=combiner, workers=workers):
                    result = execute(docs, workers, combiner, details=True)
                    self.assertEqual(result.result, ref['result'])
                    self.assertEqual(result.raw_pairs, ref['raw_pairs'])
                    self.assertEqual(result.shuffled_pairs, ref['shuffled_pairs'])
                    for field in ('mapped', 'intermediate', 'groups'):
                        self.assertEqual(result.details[field], ref[field])
                    if workers == 1:
                        self.assertEqual(result.map_pids, (os.getpid(),))
                        self.assertEqual(result.reduce_pids, (os.getpid(),))
                    else:
                        self.assertTrue(result.map_pids and result.reduce_pids)
                        self.assertNotIn(os.getpid(), result.map_pids + result.reduce_pids)

    def test_empty(self):
        self.assertEqual(execute([], 2).result, {})
        self.assertEqual(execute([], 1).raw_pairs, 0)

    def test_synthetic_dataset(self):
        docs = synthetic_documents(12, 1000, seed=42)
        self.assertEqual(docs, synthetic_documents(12, 1000, seed=42))
        self.assertNotEqual(docs, synthetic_documents(12, 1000, seed=43))
        a, b = execute(docs, 1), execute(docs, 2)
        self.assertEqual(a.result, b.result)
        self.assertEqual(sum(b.result.values()), 12000)
        self.assertEqual(b.raw_pairs, 12000)
        self.assertLess(b.shuffled_pairs, b.raw_pairs)

    def test_worker_validation(self):
        self.assertEqual(worker_counts('2,4'), [2, 4])
        with self.assertRaises(ValueError):
            execute([], 0)
