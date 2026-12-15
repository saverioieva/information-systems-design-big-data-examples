"""Persist each REST MapReduce phase for a small, single-run teaching lab.

Both benchmark modes use separate execution paths; app.persistent uses a separate database.
"""
from threading import RLock

from app.wordcount import combine, map_fn, reduce_fn, run, shuffle


class StageConflict(Exception):
    """The requested predecessor has not completed for the current pipeline."""


class Pipeline:
    def __init__(self, db):
        self.db = db
        self.lock = RLock()

    def documents(self):
        with self.lock:
            return list(self.db.documents.find({}, {'_id': 0}).sort('name', 1))

    def state(self):
        with self.lock:
            return self.db.pipeline.find_one({'_id': 'current'}, {'_id': 0}) or {
                'stage': 'empty', 'combiner': None,
            }

    def _set_state(self, stage, combiner=None):
        self.db.pipeline.replace_one(
            {'_id': 'current'},
            {'_id': 'current', 'stage': stage, 'combiner': combiner},
            upsert=True,
        )

    def _invalidate(self):
        # Publish invalid status before clearing data: incomplete writes must
        # never be treated as a completed stage after a process restart.
        self._set_state('empty')
        for name in ('mapped', 'shuffled', 'results'):
            self.db[name].delete_many({})

    def put_document(self, doc):
        with self.lock:
            self._invalidate()
            self.db.documents.replace_one(
                {'_id': doc['name']}, {'_id': doc['name'], **doc}, upsert=True,
            )

    def _require(self, stages, combiner, command):
        state = self.state()
        if state['stage'] not in stages or state['combiner'] != combiner:
            raise StageConflict(
                f'Run {command} first with combiner={str(combiner).lower()} '
                'for the current input.'
            )

    def map_stage(self, combiner=False):
        with self.lock:
            self._invalidate()
            rows = []
            for doc in self.documents():
                raw = map_fn(doc['name'], doc['content'])
                intermediate = combine(raw) if combiner else raw
                rows.append({
                    '_id': doc['name'], 'document': doc['name'],
                    'pairs': [list(pair) for pair in raw],
                    'intermediate': [list(pair) for pair in intermediate],
                })
            if rows:
                self.db.mapped.insert_many(rows)
            self._set_state('map', combiner)
            mapped = [r['pairs'] for r in rows]
            intermediate = [p for r in rows for p in r['intermediate']]
            return {'mapped': mapped, 'intermediate': intermediate,
                    'raw_pairs': sum(map(len, mapped)),
                    'shuffled_pairs': len(intermediate)}

    def shuffle_stage(self, combiner=False):
        with self.lock:
            self._require(('map', 'shuffle', 'reduce'), combiner, 'POST /map')
            self._set_state('map', combiner)
            self.db.shuffled.delete_many({})
            self.db.results.delete_many({})
            rows = self.db.mapped.find().sort('document', 1)
            groups = shuffle(p for row in rows for p in row['intermediate'])
            if groups:
                self.db.shuffled.insert_many([
                    {'_id': key, 'word': key, 'values': values}
                    for key, values in groups.items()
                ])
            self._set_state('shuffle', combiner)
            return groups

    def reduce_stage(self, combiner=False):
        with self.lock:
            self._require(('shuffle', 'reduce'), combiner, 'POST /shuffle')
            self._set_state('shuffle', combiner)
            self.db.results.delete_many({})
            rows = self.db.shuffled.find()
            result = dict(sorted(
                (reduce_fn(row['word'], row['values']) for row in rows),
                key=lambda pair: (-pair[1], pair[0]),
            ))
            if result:
                self.db.results.insert_many([
                    {'_id': word, 'word': word, 'count': count}
                    for word, count in result.items()
                ])
            self._set_state('reduce', combiner)
            return result

    def wordcount(self, combiner=False):
        # A convenience endpoint: execute all stages, not just Reduce.
        with self.lock:
            self.map_stage(combiner)
            self.shuffle_stage(combiner)
            return self.reduce_stage(combiner)

    def comparison(self):
        # An independent compute-only comparison: do not replace the
        # currently persisted teaching pipeline.
        with self.lock:
            docs = self.documents()
            a, b = run(docs), run(docs, True)
            return {'raw_pairs': a['raw_pairs'], 'with_combiner': b['shuffled_pairs'],
                    'equal_results': a['result'] == b['result'], 'result': a['result']}
