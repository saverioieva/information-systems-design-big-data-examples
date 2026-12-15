"""Sequential and local multicore MapReduce using the same Word Count functions.

This is a compute-only experiment: no HTTP, MongoDB, or external broker.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass
from multiprocessing import get_context
import os
import random
from statistics import median
from time import perf_counter

from app.console import compact_json
from app.demo import SAMPLES
from app.wordcount import map_fn, combine, shuffle, reduce_fn


@dataclass
class Execution:
    result: dict
    raw_pairs: int
    shuffled_pairs: int
    map_seconds: float
    shuffle_seconds: float
    reduce_seconds: float
    total_seconds: float
    map_pids: tuple
    reduce_pids: tuple
    details: dict | None = None


def map_task(args):
    name, content, use_combiner, details = args
    raw = map_fn(name, content)
    local = combine(raw) if use_combiner else raw
    return len(raw), local, raw if details else None, os.getpid()


def reduce_task(item):
    return reduce_fn(*item), os.getpid()


def execute(documents, workers=1, use_combiner=True, details=False):
    """One task per document and one per key; Shuffle runs in the parent.

    Pool startup/shutdown and inter-process transfers count toward total time.
    Only the tiny demo retains the full raw mapped pairs when combining.
    """
    if workers < 1:
        raise ValueError('workers must be at least 1')
    start = perf_counter()
    pool = (ProcessPoolExecutor(max_workers=workers, mp_context=get_context('spawn'))
            if workers > 1 else nullcontext(None))
    with pool as executor:
        dispatch = executor.map if executor else map
        mapped = list(dispatch(map_task, (
            (d['name'], d['content'], use_combiner, details) for d in documents
        )))
        after_map = perf_counter()
        raw_count = sum(row[0] for row in mapped)
        shuffled_count = sum(len(row[1]) for row in mapped)
        map_pids = tuple(sorted({row[3] for row in mapped}))
        groups = shuffle(pair for row in mapped for pair in row[1])
        after_shuffle = perf_counter()
        reduced = list(dispatch(reduce_task, groups.items()))
        result = dict(sorted((row[0] for row in reduced), key=lambda x: (-x[1], x[0])))
        reduce_pids = tuple(sorted({row[1] for row in reduced}))
        after_reduce = perf_counter()
    total = perf_counter() - start
    info = None
    if details:
        info = {'mapped': [row[2] for row in mapped],
                'intermediate': [pair for row in mapped for pair in row[1]],
                'groups': groups}
    return Execution(result, raw_count, shuffled_count,
                     after_map - start, after_shuffle - after_map,
                     after_reduce - after_shuffle, total, map_pids, reduce_pids, info)


def synthetic_documents(count, words, seed=42, vocabulary=256):
    """Reproducible, varied text with exactly count * words tokens."""
    if min(count, words, vocabulary) < 1:
        raise ValueError('dataset dimensions must be positive')
    rng = random.Random(seed)
    vocab = [f'word{i:04d}' for i in range(vocabulary)]
    return [{'name': f'doc{i:05d}', 'content': ' '.join(rng.choices(vocab, k=words))}
            for i in range(count)]


def demo(workers):
    docs = [{'name': name, 'content': content} for name, content in SAMPLES]
    data = execute(docs, workers=workers, use_combiner=False, details=True)
    print(f'=== {"Sequential" if workers == 1 else "Local multiprocessing"} Word Count ===')
    print(compact_json({'documents': docs, **data.details, 'result': data.result,
                        'raw_pairs': data.raw_pairs, 'shuffled_pairs': data.shuffled_pairs}))
    print(f'Map process IDs: {list(data.map_pids)}')
    print(f'Reduce process IDs: {list(data.reduce_pids)}')
    print(f'Total: {data.total_seconds:.4f} s (tiny dataset; not a speed test)')
    assert data.result == {'data': 4, 'big': 2, 'cloud': 2}
    print('PASS: expected Word Count')


def benchmark(documents, words, counts, repeats, seed, use_combiner):
    print(f'Generating {documents:,} documents x {words:,} words (seed={seed})...', flush=True)
    data = synthetic_documents(documents, words, seed)
    tokens = documents * words
    report_runs(lambda workers: execute(data, workers=workers, use_combiner=use_combiner),
                tokens, counts, repeats, use_combiner,
                reference=dict(Counter(word for doc in data for word in doc['content'].split())))


def report_runs(runner, tokens, counts, repeats, use_combiner, reference=None):
    """Use identical metrics and correctness checks for both benchmark modes."""
    print(f'Tokens: {tokens:,}; combiner: {use_combiner}; repetitions: {repeats}')
    print(f'CPU affinity: {len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()} '
          '(container CPU quotas may be lower)')
    print('Median wall-clock seconds; process startup, IPC and shutdown included in total.')
    print('Map W and Reduce W: median number of distinct processes executing tasks per phase.')
    print(f'{"Workers":>7} {"Map W":>7} {"Reduce W":>8} {"Map":>9} {"Shuffle":>9} {"Reduce":>9} {"Total":>9} {"Speedup":>9} {"Efficiency":>11}', flush=True)
    baseline = None
    expected_shuffled = None
    for workers in [1, *counts]:
        runs = []
        for _ in range(repeats):
            execution = runner(workers)
            if reference is None:
                reference = execution.result
            if expected_shuffled is None:
                expected_shuffled = execution.shuffled_pairs
            if (execution.result != reference or sum(execution.result.values()) != tokens
                    or execution.raw_pairs != tokens
                    or execution.shuffled_pairs != expected_shuffled):
                raise AssertionError('Word Count results or intermediate pair counts differ')
            runs.append(execution)
        m, s, r, total = [median(getattr(run, field) for run in runs) for field in
                          ('map_seconds', 'shuffle_seconds', 'reduce_seconds', 'total_seconds')]
        map_workers = median(len(run.map_pids) for run in runs)
        reduce_workers = median(len(run.reduce_pids) for run in runs)
        if baseline is None:
            baseline = total
        speedup = baseline / total
        print(f'{workers:7d} {map_workers:7.1f} {reduce_workers:8.1f} {m:9.4f} {s:9.4f} {r:9.4f} {total:9.4f} {speedup:8.2f}x {100*speedup/workers:10.1f}%', flush=True)
    print(f'Raw pairs: {execution.raw_pairs:,}; shuffled pairs: {execution.shuffled_pairs:,}')
    print(f'PASS: identical results for all runs ({len(reference)} distinct words).')


def positive(value):
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError('must be positive')
    return n


def worker_counts(value):
    try:
        counts = [int(x) for x in value.split(',')]
    except ValueError as exc:
        raise argparse.ArgumentTypeError('use comma-separated integers, e.g. 2,4') from exc
    if not counts or any(n < 2 for n in counts) or len(set(counts)) != len(counts):
        raise argparse.ArgumentTypeError('worker counts must be distinct integers >= 2')
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    d = commands.add_parser('demo')
    d.add_argument('--workers', type=positive, default=1)
    b = commands.add_parser('benchmark')
    b.add_argument('--documents', type=positive, default=256)
    b.add_argument('--words', type=positive, default=50000)
    b.add_argument('--workers', type=worker_counts, default=[2, 4, 8])
    b.add_argument('--repeats', type=positive, default=3)
    b.add_argument('--seed', type=int, default=42)
    b.add_argument('--combiner', action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()
    if args.command == 'demo':
        demo(args.workers)
    else:
        benchmark(args.documents, args.words, args.workers, args.repeats, args.seed, args.combiner)


if __name__ == '__main__':
    main()
