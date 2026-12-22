"""RDD analytics over identical FTGO inputs, with an independent CSV oracle."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOTS = {'hdfs': 'hdfs://namenode:8020/data/ftgo', 's3': 's3a://raw'}


def expected(root=Path('/workspace/datasets')):
    totals = defaultdict(int)
    count = 0
    for path in sorted(root.glob('orders/part-*.csv')):
        with path.open(newline='') as stream:
            for row in csv.DictReader(stream):
                count += 1
                if row['status'] == 'DELIVERED':
                    totals[int(row['restaurant_id'])] += int(row['amount_cents'])
    manifest = json.loads((root / 'manifest.json').read_text())
    assert count == manifest['rows']
    assert sum(totals.values()) == manifest['delivered_revenue_cents']
    return count, dict(totals)


def analyze(sc, backend):
    def parse(line):
        row = next(csv.reader([line]))
        if row[0] == 'order_id':
            return []
        return [(int(row[1]), int(row[4]), row[5])]

    root = ROOTS[backend]
    path = root + ('/documents/' if backend == 'hdfs' else '/documents.txt')
    words = sc.textFile(path).flatMap(lambda s: s.lower().split())
    counts = dict(words.map(lambda w: (w, 1)).reduceByKey(lambda a, b: a+b).collect())
    assert counts == {'big': 2, 'data': 4, 'cloud': 2}
    rows = sc.textFile(root + '/orders/part-*.csv').flatMap(parse).cache()
    try:
        count = rows.count()
        revenue = rows.filter(lambda r: r[2] == 'DELIVERED').map(lambda r: (r[0], r[1])).reduceByKey(lambda a,b: a+b)
        result = dict(revenue.collect())
        assert (count, result) == expected(), 'Input or revenue differs from local reference; reseed both stores'
        print(backend, 'partitions:', rows.getNumPartitions(), 'orders:', count, 'revenue cents:', sum(result.values()))
        print(revenue.toDebugString().decode())
        return result
    finally:
        rows.unpersist()


def main():
    from scripts.spark_session import session
    p = argparse.ArgumentParser()
    p.add_argument('--backend', choices=['hdfs', 's3', 'both'], default='hdfs')
    args = p.parse_args()
    spark = session('FTGO RDD analytics')
    try:
        results = [analyze(spark.sparkContext, b) for b in (ROOTS if args.backend == 'both' else [args.backend])]
        if len(results) == 2:
            assert results[0] == results[1]
        print('RDD analytics OK')
    finally:
        spark.stop()


if __name__ == '__main__':
    main()
