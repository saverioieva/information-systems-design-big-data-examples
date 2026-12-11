"""CLI: small walkthrough, persistent datasets, benchmark and fault injection."""
import argparse
import json
import sys
import time
import urllib.request
from statistics import median
from app.console import compact_json
from app.datasets import sample_documents
from app.model import PARTITIONS

BASE = 'http://coordinator:8000'
dataset = sample_documents


def api(path, data=None, method='GET'):
    req = urllib.request.Request(BASE + path,
        data=None if data is None else json.dumps(data).encode(), method=method,
        headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)


def prepare(count, words, seed, mode='synthetic'):
    return api('/datasets', {'count': count, 'words': words, 'seed': seed, 'mode': mode}, 'POST')


def submit(did, fail_once=False):
    jid = api('/jobs', {'dataset_id': did, 'fail_once': fail_once}, 'POST')['job_id']
    api(f'/jobs/{jid}/advance', method='POST')
    return jid


def wait(jid, compact=False, timeout=900, progress_stream=None):
    deadline = time.monotonic() + timeout
    last_progress = None
    stream = progress_stream or sys.stdout
    while time.monotonic() < deadline:
        s = api('/jobs/' + jid)
        progress = (s['state'], s['mapped'], s['reduced'])
        if progress != last_progress:
            print(f"{s['state']}: map {s['mapped']}/{s['map_total']}, reduce {s['reduced']}/{s['reduce_total']}",
                  file=stream, flush=True)
            last_progress = progress
        if s['state'] == 'complete':
            if not compact:
                print(compact_json(s), file=stream, flush=True)
            return s
        if s['state'] in ('created', 'reducing'):
            api(f'/jobs/{jid}/advance', method='POST')
        time.sleep(0.2)
    raise SystemExit('Job timed out; inspect status and run make resume')


def verify(status, ds):
    if status['result'] != ds['reference'] or status['raw_pairs'] != ds['tokens']:
        raise AssertionError('Distributed result does not match sequential reference')
    if sum(status['partition_occurrences']) != ds['tokens']:
        raise AssertionError('Partition occurrence total does not match input')


def wait_groups(mappers, reducers, timeout=120):
    # Imported here so the pure model/CLI tests do not require a live broker.
    from confluent_kafka.admin import AdminClient
    from app.infra import BOOTSTRAP, GROUPS
    admin = AdminClient({'bootstrap.servers': BOOTSTRAP})
    expected = {GROUPS['map']: mappers, GROUPS['reduce']: reducers}
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            groups = admin.describe_consumer_groups(list(expected), request_timeout=5)
            descriptions = {g: future.result() for g, future in groups.items()}
            if all(d.state.name == 'STABLE' and len(d.members) == expected[g] and
                   sum(len(m.assignment.topic_partitions) for m in d.members) == PARTITIONS
                   for g, d in descriptions.items()):
                return
        except Exception as exc:
            print(f'Waiting for group assignment: {exc}', file=sys.stderr)
        time.sleep(1)
    raise SystemExit('Consumer groups did not stabilize; inspect make groups and make logs')


def run_job(did, fail_once=False, submit_only=False):
    ds = api('/datasets/' + did)
    jid = submit(did, fail_once)
    print('Job:', jid, flush=True)
    if submit_only:
        return
    s = wait(jid, compact=True)
    verify(s, ds)
    if fail_once and not s['injected_failure']:
        raise AssertionError('Fault injection did not occur')
    # Limit large result previews, but retain complete API/MongoDB results.
    if len(s['result']) > 20:
        result = s.pop('result')
        s['distinct_words'] = len(result)
        s['result_preview'] = dict(list(result.items())[:10])
    print(compact_json(s))
    print('PASS: identical to sequential reference')


def benchmark(did, workers, repeats):
    wait_groups(workers, workers)
    ds = api('/datasets/' + did)
    runs = []
    for i in range(repeats):
        jid = submit(did)
        print(f'{workers}+{workers} workers; repeat {i+1}/{repeats}; job {jid}', file=sys.stderr)
        s = wait(jid, compact=True, progress_stream=sys.stderr)
        verify(s, ds)
        runs.append(s)
    m, tail, total = [median(row[key] for row in runs) for key in
                      ('map_seconds', 'tail_seconds', 'elapsed_seconds')]
    print(f'{workers}\t{m:.4f}\t{tail:.4f}\t{total:.4f}\t'
          f'{median(len(r["mapper_workers"]) for r in runs):.1f}\t'
          f'{median(len(r["reducer_workers"]) for r in runs):.1f}')
    print(f'PASS: {ds["tokens"]:,} tokens; {runs[-1]["shuffled_pairs"]:,} combined pairs; '
          f'{len(ds["reference"])} distinct words', file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('seed', 'run', 'submit', 'skew', 'fault', 'prepare'):
        p = sub.add_parser(name)
        p.add_argument('--count', type=int, default=12)
        p.add_argument('--words', type=int, default=50000)
        p.add_argument('--seed', type=int, default=42)
        p.add_argument('--dataset', default='')
        p.add_argument('--mode', choices=['sample', 'synthetic', 'skew'], default='sample')
    b = sub.add_parser('benchmark')
    b.add_argument('--dataset', required=True)
    b.add_argument('--workers', type=int, choices=range(1, PARTITIONS+1), required=True)
    b.add_argument('--repeats', type=int, default=3)
    for name in ('status', 'wait'):
        p = sub.add_parser(name)
        p.add_argument('--job', default='')
    g = sub.add_parser('ready')
    g.add_argument('--mappers', type=int, required=True)
    g.add_argument('--reducers', type=int, required=True)
    a = parser.parse_args()
    if a.command == 'ready':
        wait_groups(a.mappers, a.reducers)
    elif a.command == 'benchmark':
        if a.repeats < 1:
            parser.error('repeats must be positive')
        benchmark(a.dataset, a.workers, a.repeats)
    elif a.command in ('status', 'wait'):
        jid = a.job or api('/jobs/latest')['job_id']
        if a.command == 'status':
            print(compact_json(api('/jobs/' + jid)))
        else:
            api(f'/jobs/{jid}/advance', method='POST')
            s = wait(jid)
            verify(s, api('/datasets/' + s['dataset_id']))
    elif a.command in ('seed', 'prepare'):
        info = prepare(a.count, a.words, a.seed, a.mode)
        print(info['dataset_id'] if a.command == 'prepare' else compact_json(info))
    else:
        did = a.dataset or prepare(a.count, a.words, a.seed,
                                   'skew' if a.command == 'skew' else a.mode)['dataset_id']
        run_job(did, fail_once=a.command == 'fault', submit_only=a.command == 'submit')


if __name__ == '__main__':
    main()
