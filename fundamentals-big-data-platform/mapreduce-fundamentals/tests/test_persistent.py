"""Exercise the actual coordinator and spawned workers with a MongoDB double.

The Makefile smoke target exercises the real MongoDB server separately.
"""
from copy import deepcopy
import os
import unittest
from unittest.mock import patch

from app import persistent
from app.local import synthetic_documents
from app.wordcount import run
from tests.test_pipeline import Database, Collection


class BenchmarkCollection(Collection):
    def create_index(self, key):
        self.index = key


class BenchmarkDatabase(Database):
    def __init__(self):
        for name in ('documents', 'mapped', 'shuffled', 'results', 'pipeline'):
            setattr(self, name, BenchmarkCollection())


class PersistentTests(unittest.TestCase):
    def setUp(self):
        self.db = BenchmarkDatabase()
        self.docs = [{'name': 'a', 'content': 'Big data big.'},
                     {'name': 'b', 'content': 'data cloud'},
                     {'name': 'c', 'content': 'cloud data data'}]
        persistent.seed(self.db, self.docs)

    def test_equivalence_and_persistence(self):
        for combiner in (False, True):
            ref = run(self.docs, combiner)
            for workers in (1, 2):
                with self.subTest(combiner=combiner, workers=workers):
                    result = persistent.execute(self.db, workers, combiner)
                    self.assertEqual(result.result, ref['result'])
                    self.assertEqual(result.raw_pairs, ref['raw_pairs'])
                    self.assertEqual(result.shuffled_pairs, ref['shuffled_pairs'])
                    self.assertEqual(dict(persistent.stored_groups(self.db)), ref['groups'])
                    self.assertEqual({r['word']: r['count'] for r in self.db.results.find()}, ref['result'])
                    state = self.db.pipeline.find_one({'_id': 'current'})
                    self.assertEqual(state['stage'], 'reduce')
                    self.assertEqual(state['workers'], workers)
                    self.assertEqual(state['combiner'], combiner)
                    if workers == 1:
                        self.assertEqual(result.map_pids, (os.getpid(),))
                        self.assertEqual(result.reduce_pids, (os.getpid(),))
                    else:
                        self.assertTrue(result.map_pids and result.reduce_pids)
                        self.assertNotIn(os.getpid(), result.map_pids + result.reduce_pids)

    def test_chunks_and_repetition_replace_outputs(self):
        with patch.object(persistent, 'CHUNK_SIZE', 2):
            result = persistent.execute(self.db, 1, False)
            self.assertEqual(result.result, run(self.docs)['result'])
            self.assertTrue(all(len(r['intermediate']) <= 2 for r in self.db.mapped.find()))
            self.assertTrue(all(len(r['values']) <= 2 for r in self.db.shuffled.find()))
            self.assertGreater(len(self.db.mapped.rows), len(self.docs))
            self.assertGreater(len(self.db.shuffled.rows), len(result.result))
            original = deepcopy(self.db.documents.rows)
            self.assertEqual(persistent.execute(self.db, 1, True).result, result.result)
            self.assertEqual(self.db.documents.rows, original)
            self.assertEqual(sum(len(r['intermediate']) for r in self.db.mapped.find()), 6)

    def test_reads_persisted_intermediates_and_results(self):
        # Modify stored Map output after writing, and then stored Shuffle output.
        # If either phase consumed RAM instead of MongoDB, the assertion fails.
        original_map = self.db.mapped.insert_many
        def modified_map(rows):
            original_map(rows)
            for row in rows:
                for pair in self.db.mapped.rows[row['_id']]['intermediate']:
                    pair[1] *= 2
        original_shuffle = self.db.shuffled.insert_many
        def modified_shuffle(rows):
            original_shuffle(rows)
            for row in rows:
                stored = self.db.shuffled.rows[row['_id']]
                stored['values'] = [v * 3 for v in stored['values']]
        original_results = self.db.results.insert_many
        def modified_results(rows):
            original_results(rows)
            for row in rows:
                self.db.results.rows[row['_id']]['count'] += 1
        with (patch.object(self.db.mapped, 'insert_many', side_effect=modified_map),
              patch.object(self.db.shuffled, 'insert_many', side_effect=modified_shuffle),
              patch.object(self.db.results, 'insert_many', side_effect=modified_results)):
            result = persistent.execute(self.db, 1, True)
        self.assertEqual(result.result, {k: v * 6 + 1 for k, v in run(self.docs)['result'].items()})

    def test_failure_does_not_publish_completed_stage(self):
        with patch.object(self.db.shuffled, 'insert_many', side_effect=RuntimeError('write failed')):
            with self.assertRaises(RuntimeError):
                persistent.execute(self.db)
        self.assertEqual(self.db.pipeline.find_one({'_id': 'current'})['stage'], 'map')
        self.assertFalse(self.db.results.rows)
        self.assertEqual(persistent.execute(self.db).result, run(self.docs)['result'])

    def test_seed_replaces_only_benchmark_input_and_outputs(self):
        persistent.execute(self.db)
        other = synthetic_documents(4, 25)
        persistent.seed(self.db, other)
        self.assertFalse(self.db.results.rows or self.db.pipeline.rows)
        self.assertEqual(persistent.execute(self.db).result, run(other)['result'])
        with self.assertRaises(ValueError):
            persistent.execute(self.db, workers=0)

    def test_large_document_guard_preserves_existing_input(self):
        before = deepcopy(self.db.documents.rows)
        with self.assertRaises(ValueError):
            persistent.seed(self.db, [{'name': 'oversize', 'content': 'a' * (8 * 1024 * 1024 + 1)}])
        self.assertEqual(self.db.documents.rows, before)

    def test_benchmark_checks_all_configurations(self):
        from contextlib import redirect_stdout
        from io import StringIO
        output = StringIO()
        with redirect_stdout(output):
            persistent.benchmark(self.db, 4, 100, [2], 1, 42, False)
        self.assertIn('PASS: identical results for all runs', output.getvalue())
        self.assertEqual(sum(r['count'] for r in self.db.results.find()), 400)
        self.assertEqual(self.db.pipeline.find_one({'_id': 'current'})['workers'], 2)


if __name__ == '__main__':
    unittest.main()
