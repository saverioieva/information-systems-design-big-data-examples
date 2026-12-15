"""Local MapReduce benchmark with MongoDB-backed stage boundaries.

Only the coordinator accesses MongoDB. Workers run the same pure functions as
app.local. The benchmark owns a separate database, not the REST teaching data.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from itertools import groupby, islice
from multiprocessing import get_context
import os
from time import perf_counter

from app.local import (Execution, map_task, reduce_task, synthetic_documents,
                       positive, worker_counts, report_runs)
from app.wordcount import shuffle

DATABASE = 'lab_benchmark'
CHUNK_SIZE = 4096
BATCH_SIZE = 32


def chunks(items, size):
    iterator = iter(items)
    while part := list(islice(iterator, size)):
        yield part


def write_batches(collection, rows):
    for batch in chunks(rows, BATCH_SIZE):
        collection.insert_many(batch)


def seed(db, documents):
    # Synthetic text is ASCII; leave ample room below MongoDB's 16 MiB limit.
    if any(len(d['content'].encode('utf-8')) > 8 * 1024 * 1024 for d in documents):
        raise ValueError('Input document exceeds 8 MiB; reduce WORDS')
    db.pipeline.delete_many({})
    for name in ('documents', 'mapped', 'shuffled', 'results'):
        db[name].delete_many({})
    write_batches(db.documents, ({'_id': d['name'], **d} for d in documents))
    db.shuffled.create_index('word')


def prepare(db):
    """Clear only benchmark outputs, outside the measured interval."""
    db.pipeline.delete_many({})
    for name in ('mapped', 'shuffled', 'results'):
        db[name].delete_many({})


def map_rows(name, pairs):
    for index, part in enumerate(chunks(pairs, CHUNK_SIZE)):
        yield {'_id': f'{name}:{index}', 'document': name, 'chunk': index,
               'intermediate': [list(pair) for pair in part]}


def shuffle_rows(groups):
    for word, values in groups.items():
        for index, part in enumerate(chunks(values, CHUNK_SIZE)):
            yield {'_id': f'{word}:{index}', 'word': word, 'chunk': index,
                   'values': part}


def stored_groups(db):
    # The order of values within a key is immaterial for summation.
    for word, rows in groupby(db.shuffled.find().sort('word', 1),
                              key=lambda row: row['word']):
        yield word, [value for row in rows for value in row['values']]


def execute(db, workers=1, use_combiner=True):
    """Read and persist each stage; no stage consumes the previous RAM output."""
    if workers < 1:
        raise ValueError('workers must be at least 1')
    prepare(db)
    start = perf_counter()
    state = {'_id': 'current', 'workers': workers, 'combiner': use_combiner}

    def mark(stage, **fields):
        state.update(stage=stage, **fields)
        db.pipeline.replace_one({'_id': 'current'}, state, upsert=True)

    pool = (ProcessPoolExecutor(max_workers=workers, mp_context=get_context('spawn'))
            if workers > 1 else nullcontext(None))
    with pool as executor:
        dispatch = executor.map if executor else map
        mark('running')
        docs = list(db.documents.find().sort('_id', 1))
        tasks = ((d['name'], d['content'], use_combiner, False) for d in docs)
        raw_count = shuffled_count = 0
        map_pids = set()
        for doc, (raw, pairs, _, pid) in zip(docs, dispatch(map_task, tasks), strict=True):
            raw_count += raw
            shuffled_count += len(pairs)
            map_pids.add(pid)
            write_batches(db.mapped, map_rows(doc['name'], pairs))
        del docs, tasks
        mark('map', raw_pairs=raw_count, shuffled_pairs=shuffled_count)
        after_map = perf_counter()

        # Reload Map output from MongoDB, rather than forwarding the RAM pairs.
        groups = shuffle(pair for row in db.mapped.find()
                         for pair in row['intermediate'])
        write_batches(db.shuffled, shuffle_rows(groups))
        del groups
        mark('shuffle')
        after_shuffle = perf_counter()

        reduce_pids = set()
        def result_rows():
            for (word, count), pid in dispatch(reduce_task, stored_groups(db)):
                reduce_pids.add(pid)
                yield {'_id': word, 'word': word, 'count': count}
        write_batches(db.results, result_rows())
        result = dict(sorted(((row['word'], row['count']) for row in db.results.find()),
                             key=lambda pair: (-pair[1], pair[0])))
        mark('reduce')
        after_reduce = perf_counter()
    total = perf_counter() - start
    return Execution(result, raw_count, shuffled_count,
                     after_map - start, after_shuffle - after_map,
                     after_reduce - after_shuffle, total,
                     tuple(sorted(map_pids)), tuple(sorted(reduce_pids)))


def benchmark(db, documents, words, counts, repeats, seed_value, use_combiner):
    # word0000 + separator uses at most nine bytes per synthetic word.
    if words > 900000:
        raise ValueError('WORDS must not exceed 900000 for this benchmark')
    print(f'Generating {documents:,} documents x {words:,} words (seed={seed_value})...', flush=True)
    data = synthetic_documents(documents, words, seed_value)
    expected = Counter(word for doc in data for word in doc['content'].split())
    seed(db, data)
    del data
    print(f'Persistent benchmark: {DATABASE}; input generation, seeding and output cleanup excluded.')
    print('Stage reads, acknowledged writes and final result read included; one MongoDB coordinator.')
    report_runs(lambda workers: execute(db, workers, use_combiner),
                documents * words, counts, repeats, use_combiner, reference=dict(expected))
    print(f'Inspect {DATABASE}.documents, mapped, shuffled, results and pipeline in Mongo Express.')
    print('The final repetition remains stored. The REST teaching database lab is unchanged.')


def main():
    from pymongo import MongoClient
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--documents', type=positive, default=256)
    parser.add_argument('--words', type=positive, default=50000)
    parser.add_argument('--workers', type=worker_counts, default=[2, 4, 8])
    parser.add_argument('--repeats', type=positive, default=3)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--combiner', action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()
    with MongoClient(os.environ.get('MONGO_URI', 'mongodb://mongo:27017/'),
                     serverSelectionTimeoutMS=5000) as client:
        client.admin.command('ping')
        benchmark(client[DATABASE], args.documents, args.words, args.workers,
                  args.repeats, args.seed, args.combiner)


if __name__ == '__main__':
    main()
