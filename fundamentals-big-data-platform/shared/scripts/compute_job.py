"""Read FTGO CSV objects, aggregate delivered revenue, and persist a report in S3."""
import argparse
import csv
import io
import json
from collections import defaultdict
from scripts.s3_tools import wait_s3, buckets

REPORT_KEY = 'restaurant-revenue/report.csv'
FIELDS = ('restaurant_id', 'orders', 'revenue_cents')


def read_bytes(s3, bucket, key):
    body = s3.get_object(Bucket=bucket, Key=key)['Body']
    try:
        return body.read()
    finally:
        body.close()


def manifest(s3):
    return json.loads(read_bytes(s3, 'raw', 'manifest.json'))


def validate_totals(rows, expected):
    if (sum(r[1] for r in rows) != expected['delivered'] or
            sum(r[2] for r in rows) != expected['delivered_revenue_cents']):
        raise ValueError('Report totals do not match the manifest')


def verify_report(s3):
    data = read_bytes(s3, 'reports', REPORT_KEY)
    rows = [tuple(int(r[k]) for k in FIELDS)
            for r in csv.DictReader(io.StringIO(data.decode('utf-8')))]
    validate_totals(rows, manifest(s3))
    return rows


def run(s3):
    expected = manifest(s3)
    groups = defaultdict(lambda: [0, 0])
    count = 0
    for page in s3.get_paginator('list_objects_v2').paginate(Bucket='raw', Prefix='orders/'):
        for obj in page.get('Contents', []):
            key = obj['Key']
            if not key.startswith('orders/part-') or not key.endswith('.csv'):
                continue
            body = s3.get_object(Bucket='raw', Key=key)['Body']
            # Iterate over CSV lines without downloading to a local dataset directory.
            # The generated FTGO data contains no embedded newlines in fields.
            try:
                for record in csv.DictReader(line.decode('utf-8') for line in body.iter_lines()):
                    count += 1
                    if record['status'] == 'DELIVERED':
                        group = groups[int(record['restaurant_id'])]
                        group[0] += 1
                        group[1] += int(record['amount_cents'])
            finally:
                body.close()
    if count != expected['rows']:
        raise ValueError(f'Input rows: {count}; expected {expected["rows"]}')
    rows = [(rid, *values) for rid, values in sorted(groups.items())]
    validate_totals(rows, expected)
    out = io.StringIO(newline='')
    writer = csv.writer(out)
    writer.writerow(FIELDS)
    writer.writerows(rows)
    s3.put_object(Bucket='reports', Key=REPORT_KEY,
                  Body=out.getvalue().encode('utf-8'), ContentType='text/csv')
    if verify_report(s3) != rows:
        raise ValueError('Persisted report differs from computed report')
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    s3 = wait_s3()
    if args.verify_only:
        rows = verify_report(s3)
    else:
        buckets(s3)
        rows = run(s3)
    print(f'{"RESTAURANT":>10} {"ORDERS":>10} {"REVENUE (CENTS)":>18}')
    for rid, count, revenue in sorted(rows, key=lambda r: (-r[2], r[0]))[:10]:
        print(f'{rid:>10} {count:>10} {revenue:>18}')
    print(f'Total delivered orders: {sum(r[1] for r in rows)}')
    print(f'Total delivered revenue (cents): {sum(r[2] for r in rows)}')
    print('Persisted S3 report verified')


if __name__ == '__main__':
    main()
