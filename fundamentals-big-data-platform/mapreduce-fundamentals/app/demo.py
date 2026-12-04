import json
import sys
import urllib.request

from app.wordcount import run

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
        print(call('/documents', 'POST', {'name': name, 'content': content}))


def show(title, value):
    print(f'\n=== {title} ===', flush=True)
    print(json.dumps(value, indent=2), flush=True)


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


def main():
    a = sys.argv[1]
    if a == 'seed':
        seed()
    elif a == 'demo':
        demo()
    elif a == 'compare-combiner':
        print(json.dumps(call('/comparison'), indent=2))
    elif a == 'smoke':
        a = call('/comparison')
        assert a['result'] == {'data': 4, 'big': 2, 'cloud': 2}, a
        assert a['equal_results'] and a['raw_pairs'] == 8 and a['with_combiner'] == 6, a
        print('PASS: expected Word Count and combiner result')
    else:
        print(json.dumps(call('/' + a, 'POST'), indent=2))


if __name__ == '__main__':
    main()
