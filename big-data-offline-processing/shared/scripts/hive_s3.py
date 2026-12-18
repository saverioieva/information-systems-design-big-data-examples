"""HiveQL on S3A, with exact comparisons against the same HDFS input."""
import argparse
import json
from datetime import date
from pathlib import Path

from scripts.hive_client import connect, query, run_file
from scripts.s3_tools import wait_s3

ROOT = Path('/workspace')
FORMATS = ('orc', 'parquet')


def setup(conn):
    run_file(ROOT / 'hive/sql/01-tables.sql', conn)
    run_file(ROOT / 'hive/sql/03-s3.sql', conn)
    # Static overwrite for each known partition would launch many jobs. Instead
    # drop existing lab-owned partitions (including stale dates after reseeding)
    # and populate both formats with one dynamic insert each.
    s3 = wait_s3()
    for fmt in FORMATS:
        table = f'ftgo_s3.orders_{fmt}'
        for (partition,) in query(f'SHOW PARTITIONS {table}', conn)[1]:
            day = partition.split('=', 1)[1]
            day = date.fromisoformat(day).isoformat()
            query(f"ALTER TABLE {table} DROP IF EXISTS PARTITION (order_date='{day}')", conn)
        # External partition drops do not necessarily remove data. Clear only
        # this lab's dedicated output prefix before rebuilding.
        prefix = f'hive-object-storage/{fmt}/'
        keys = [o['Key'] for page in s3.get_paginator('list_objects_v2').paginate(Bucket='curated', Prefix=prefix)
                for o in page.get('Contents', [])]
        for key in keys:
            s3.delete_object(Bucket='curated', Key=key)
        query(f'''INSERT OVERWRITE TABLE {table} PARTITION (order_date)
            SELECT order_id,restaurant_id,customer_id,amount_cents,status,
                   delivery_minutes,order_date FROM ftgo_s3.orders_csv''', conn)


def verify(conn):
    manifest = json.loads((ROOT / 'datasets/manifest.json').read_text())
    expected = (manifest['rows'], manifest['delivered_revenue_cents'])
    tables = ['ftgo.orders_csv', 'ftgo_s3.orders_csv'] + [f'ftgo_s3.orders_{f}' for f in FORMATS]
    for table in tables:
        result = query(f"SELECT COUNT(*), SUM(CASE WHEN status='DELIVERED' THEN amount_cents ELSE 0 END) FROM {table}", conn)[1][0]
        assert tuple(result) == expected, (table, result, expected)
        counts = dict(query(f'SELECT order_date, COUNT(*) FROM {table} GROUP BY order_date', conn)[1])
        assert counts == manifest['by_date'], (table, counts)
    day = sorted(manifest['by_date'])[0]
    sql = f"SELECT SUM(amount_cents) FROM {{}} WHERE order_date='{day}'"
    baseline = query(sql.format(tables[0]), conn)[1]
    for table in tables[1:]:
        assert query(sql.format(table), conn)[1] == baseline, table
    s3 = wait_s3()
    for fmt in FORMATS:
        prefix = f'hive-object-storage/{fmt}/order_date={day}/'
        objects = [o for page in s3.get_paginator('list_objects_v2').paginate(Bucket='curated', Prefix=prefix)
                   for o in page.get('Contents', []) if o['Size'] > 0 and not o['Key'].split('/')[-1].startswith(('_', '.'))]
        assert objects, prefix
    print('Hive S3 smoke OK: exact totals, partitions, HDFS parity and S3 objects')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['setup', 'smoke'])
    args = parser.parse_args()
    conn = connect()
    try:
        setup(conn)
        if args.action == 'smoke':
            verify(conn)
    finally:
        conn.close()


if __name__ == '__main__':
    main()
