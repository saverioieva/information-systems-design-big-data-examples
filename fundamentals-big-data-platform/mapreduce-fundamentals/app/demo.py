import json
import sys
import urllib.request
from urllib.error import HTTPError

from app.wordcount import run
from app.console import compact_json

BASE = 'http://api:8000'
SAMPLES = [('a', 'Big data big'), ('b', 'Data cloud'), ('c', 'Cloud data data')]


def call(path, method='GET', data=None):
    req = urllib.request.Request(
        BASE + path, data=None if data is None else json.dumps(data).encode(),
        headers={'Content-Type': 'application/json'}, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def seed():
    for name, content in SAMPLES:
        print(json.dumps(call('/documents', 'POST', {'name': name, 'content': content})))


def show(title, value):
    print(f'\n=== {title} ===', flush=True)
    print(compact_json(value), flush=True)


def demo():
    seed()
    docs = call('/documents')
    if len(docs) != len(SAMPLES):
        print('NOTE: Existing extra documents are preserved and included in the counts.')
    show('1. Input documents (MongoDB)', docs)
    mapped = call('/map', 'POST')
    show('2. Map: pairs per document', mapped['mapped'])
    grouped = call('/shuffle', 'POST')
    show('3. Shuffle: group values by key', grouped)
    result = call('/reduce', 'POST')
    show('4. Reduce: sum counts per key', result)
    expected = run(docs)
    assert mapped['raw_pairs'] == expected['raw_pairs'], mapped
    assert grouped == expected['groups'], grouped
    assert result == expected['result'], result
    print('PASS: Map, Shuffle and Reduce agree with the reference calculation.')


def smoke():
    # Check the real persisted records as well as the REST responses.
    from pymongo import MongoClient
    with MongoClient('mongodb://mongo:27017/', serverSelectionTimeoutMS=3000) as client:
        db = client.lab
        docs = call('/documents')
        for combiner in (True, False):
            suffix = '?combiner=true' if combiner else ''
            expected = run(docs, combiner)
            mapped = call('/map' + suffix, 'POST')
            assert mapped['raw_pairs'] == 8, mapped
            assert mapped['shuffled_pairs'] == (6 if combiner else 8), mapped
            assert db.mapped.count_documents({}) == 3
            assert db.shuffled.count_documents({}) == db.results.count_documents({}) == 0
            assert call('/pipeline') == {'stage': 'map', 'combiner': combiner}
            rows = list(db.mapped.find().sort('document', 1))
            assert [r['pairs'] for r in rows] == mapped['mapped']
            assert [p for r in rows for p in r['intermediate']] == mapped['intermediate']
            groups = call('/shuffle' + suffix, 'POST')
            assert groups == expected['groups'], groups
            assert {r['word']: r['values'] for r in db.shuffled.find()} == groups
            assert call('/pipeline') == {'stage': 'shuffle', 'combiner': combiner}
            assert call('/reduce' + suffix, 'POST') == {'data': 4, 'big': 2, 'cloud': 2}
            assert {r['word']: r['count'] for r in db.results.find()} == expected['result']
            assert call('/pipeline') == {'stage': 'reduce', 'combiner': combiner}
        comparison = call('/comparison')
        assert comparison['equal_results'] and comparison['raw_pairs'] == 8 and comparison['with_combiner'] == 6
    print('PASS: expected Word Count, persisted stages and combiner result')


def main():
    a = sys.argv[1]
    if a == 'seed':
        seed()
    elif a == 'demo':
        demo()
    elif a == 'compare-combiner':
        print(compact_json(call('/comparison')))
    elif a == 'smoke':
        smoke()
    else:
        suffix = '?combiner=true' if '--combiner' in sys.argv[2:] else ''
        print(compact_json(call('/' + a + suffix, 'POST')))


if __name__ == '__main__':
    try:
        main()
    except HTTPError as exc:
        print(f'HTTP {exc.code}: {exc.read().decode()}', file=sys.stderr)
        sys.exit(1)
