"""Read-only HTTP clients for the classroom HDFS and MapReduce services."""
import csv
import io
import json
from collections import defaultdict
from urllib.parse import quote, urlencode
from urllib.request import urlopen


def read(url):
    with urlopen(url, timeout=30) as response:
        return response.read()


def webhdfs(path, op):
    return read('http://namenode:9870/webhdfs/v1' + quote(path, safe='/') + '?' + urlencode({'op': op, 'user.name': 'root'}))


def listing(path):
    return json.loads(webhdfs(path, 'LISTSTATUS'))['FileStatuses']['FileStatus']


def files(path, prefix):
    return [path + '/' + f['pathSuffix'] for f in listing(path) if f['type'] == 'FILE' and f['pathSuffix'].startswith(prefix)]


def expected_revenue():
    totals = defaultdict(int)
    rows = delivered = 0
    for path in files('/data/ftgo/orders', 'part-'):
        for row in csv.DictReader(io.StringIO(webhdfs(path, 'OPEN').decode())):
            rows += 1
            if row['status'] == 'DELIVERED':
                delivered += 1
                totals[int(row['restaurant_id'])] += int(row['amount_cents'])
    manifest = json.loads(webhdfs('/data/ftgo/manifest.json', 'OPEN'))
    assert (rows, delivered, sum(totals.values())) == (manifest['rows'], manifest['delivered'], manifest['delivered_revenue_cents']), 'Input differs from manifest'
    return dict(totals)


def actual_revenue():
    totals = {}
    for path in files('/lab/ch7-ftgo-revenue', 'part-'):
        for line in webhdfs(path, 'OPEN').decode().splitlines():
            key, value = map(int, line.split('\t'))
            assert key not in totals, f'Duplicate reducer key {key}'
            totals[key] = value
    return totals


def verify():
    expected, actual = expected_revenue(), actual_revenue()
    assert expected == actual, 'Distributed output differs from reference aggregation'
    print(f'PASS: {len(actual)} restaurants, {sum(actual.values())} delivered revenue cents')


def history(path=''):
    return json.loads(read('http://historyserver:19888/ws/v1/history/mapreduce/jobs' + path))


if __name__ == '__main__':
    verify()
