"""Exercise the persisted-stage contract without requiring a MongoDB server.

The smoke test checks the actual MongoDB collections and HTTP endpoints.
"""
import unittest
from copy import deepcopy
from unittest.mock import patch

from app.pipeline import Pipeline, StageConflict
from app.wordcount import run


class Cursor(list):
    def sort(self, key, direction):
        return Cursor(sorted(self, key=lambda row: row[key], reverse=direction < 0))


class Collection:
    def __init__(self):
        self.rows = {}

    def find(self, query=None, projection=None):
        query = query or {}
        return Cursor([
            {k: deepcopy(v) for k, v in row.items()
             if not projection or projection.get(k, 1)}
            for row in self.rows.values()
            if all(row.get(k) == v for k, v in query.items())
        ])

    def find_one(self, query, projection=None):
        return next(iter(self.find(query, projection)), None)

    def replace_one(self, query, row, upsert=False):
        assert upsert and query['_id'] == row['_id']
        self.rows[row['_id']] = deepcopy(row)

    def insert_many(self, rows):
        for row in rows:
            if row['_id'] in self.rows:
                raise ValueError('duplicate key')
            self.rows[row['_id']] = deepcopy(row)

    def delete_many(self, query):
        assert not query
        self.rows.clear()


class Database:
    def __init__(self):
        for name in ('documents', 'mapped', 'shuffled', 'results', 'pipeline'):
            setattr(self, name, Collection())

    def __getitem__(self, name):
        return getattr(self, name)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.pipeline = Pipeline(self.db)
        self.docs = [{'name': name, 'content': content} for name, content in
                     [('a', 'Big data big'), ('b', 'Data cloud'), ('c', 'Cloud data data')]]
        for doc in self.docs:
            self.pipeline.put_document(doc)

    def test_persisted_stages_and_restart(self):
        expected = run(self.docs)
        result = self.pipeline.map_stage()
        self.assertEqual(result['raw_pairs'], 8)
        self.assertEqual(len(self.db.mapped.rows), 3)
        self.assertEqual(self.db.mapped.rows['a']['pairs'], [['big', 1], ['data', 1], ['big', 1]])
        self.assertEqual(self.pipeline.state(), {'stage': 'map', 'combiner': False})
        self.assertFalse(self.db.shuffled.rows)
        self.assertFalse(self.db.results.rows)
        restarted = Pipeline(self.db)
        with patch('app.pipeline.map_fn', side_effect=AssertionError('Map must not rerun')):
            self.assertEqual(restarted.shuffle_stage(), expected['groups'])
        self.assertEqual(self.db.shuffled.rows['data']['values'], [1, 1, 1, 1])
        self.assertFalse(self.db.results.rows)
        with patch('app.pipeline.shuffle', side_effect=AssertionError('Shuffle must not rerun')):
            self.assertEqual(restarted.reduce_stage(), expected['result'])
        self.assertEqual(self.db.results.rows['data']['count'], 4)
        self.assertEqual(restarted.state(), {'stage': 'reduce', 'combiner': False})

    def test_predecessor_and_combiner_conflicts(self):
        with self.assertRaises(StageConflict):
            self.pipeline.shuffle_stage()
        with self.assertRaises(StageConflict):
            self.pipeline.reduce_stage()
        self.pipeline.map_stage(True)
        with self.assertRaises(StageConflict):
            self.pipeline.shuffle_stage(False)
        self.pipeline.shuffle_stage(True)
        with self.assertRaises(StageConflict):
            self.pipeline.reduce_stage(False)
        self.assertEqual(self.pipeline.reduce_stage(True), run(self.docs)['result'])

    def test_combiner_persists_both_pair_sets(self):
        mapped = self.pipeline.map_stage(True)
        self.assertEqual((mapped['raw_pairs'], mapped['shuffled_pairs']), (8, 6))
        self.assertEqual(self.db.mapped.rows['a']['intermediate'], [['big', 2], ['data', 1]])
        self.assertEqual(self.pipeline.shuffle_stage(True)['big'], [2])
        self.assertEqual(self.pipeline.reduce_stage(True), run(self.docs)['result'])

    def test_document_update_invalidates_outputs(self):
        self.pipeline.wordcount()
        self.pipeline.put_document({'name': 'd', 'content': 'Cloud, DATA!'})
        self.assertEqual(self.pipeline.state()['stage'], 'empty')
        for name in ('mapped', 'shuffled', 'results'):
            self.assertFalse(self.db[name].rows)
        with self.assertRaises(StageConflict):
            self.pipeline.reduce_stage()
        self.assertEqual(self.pipeline.wordcount(), {'data': 5, 'cloud': 3, 'big': 2})

    def test_rerun_clears_downstream(self):
        self.pipeline.wordcount()
        self.pipeline.shuffle_stage()
        self.assertFalse(self.db.results.rows)
        self.pipeline.reduce_stage()
        self.pipeline.map_stage()
        self.assertFalse(self.db.shuffled.rows)
        self.assertFalse(self.db.results.rows)
        self.assertEqual(self.pipeline.state()['stage'], 'map')

    def test_comparison_does_not_replace_persisted_pipeline(self):
        self.pipeline.wordcount(True)
        before = deepcopy(self.db.results.rows)
        self.assertTrue(self.pipeline.comparison()['equal_results'])
        self.assertEqual(self.db.results.rows, before)
        self.assertEqual(self.pipeline.state(), {'stage': 'reduce', 'combiner': True})

    def test_empty_input_pipeline(self):
        pipeline = Pipeline(Database())
        self.assertEqual(pipeline.wordcount(), {})
        self.assertEqual(pipeline.state()['stage'], 'reduce')

    def test_failed_stage_not_marked_complete(self):
        self.pipeline.map_stage()
        with patch.object(self.db.shuffled, 'insert_many', side_effect=RuntimeError('write failed')):
            with self.assertRaises(RuntimeError):
                self.pipeline.shuffle_stage()
        self.assertEqual(self.pipeline.state()['stage'], 'map')
        with self.assertRaises(StageConflict):
            self.pipeline.reduce_stage()
        self.pipeline.shuffle_stage()
        self.assertEqual(self.pipeline.reduce_stage(), run(self.docs)['result'])


if __name__ == '__main__':
    unittest.main()
