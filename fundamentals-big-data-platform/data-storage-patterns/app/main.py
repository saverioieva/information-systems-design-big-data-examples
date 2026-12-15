"""One ETL snapshot, two physical warehouse engines, shared analytical SQL."""
import argparse
import hashlib
import json
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from statistics import median
from time import perf_counter, sleep

from app import lake, olap, star_access
from app.console import format_table
from app.model import COLUMNS, generate, star_schema, transform

STAGED = Path('/data/staged.jsonl')
SQL = Path(__file__).resolve().parents[1] / 'sql'
QUERIES = {
    'quality': 'SELECT * FROM warehouse.quality ORDER BY reason',
    'fact_orders': 'SELECT * FROM warehouse.fact_orders ORDER BY order_id',
    'dim_date': 'SELECT * FROM warehouse.dim_date ORDER BY day',
    'dim_restaurant': 'SELECT * FROM warehouse.dim_restaurant ORDER BY restaurant_id',
    'dim_customer': 'SELECT * FROM warehouse.dim_customer ORDER BY customer_id',
    'sales': 'SELECT * FROM marts.sales ORDER BY day, restaurant_id',
    'delivery': 'SELECT * FROM marts.delivery ORDER BY restaurant_id',
    'analysis': (SQL / 'analysis.sql').read_text().strip().rstrip(';'),
}
ENGINES = ('PostgreSQL', 'ClickHouse')


@contextmanager
def pg():
    import psycopg
    with psycopg.connect('host=postgres dbname=analytics user=lab password=lab connect_timeout=5') as conn:
        yield conn


@contextmanager
def ch():
    import clickhouse_connect
    client = clickhouse_connect.get_client(host='clickhouse', port=8123,
                                           username='lab', password='lab',
                                           connect_timeout=5)
    try:
        yield client
    finally:
        client.close()


def query(engine, sql):
    if engine == 'PostgreSQL':
        with pg() as conn:
            cur = conn.execute(sql)
            return [x.name for x in cur.description], cur.fetchall()
    with ch() as client:
        result = client.query(sql)
        return list(result.column_names), result.result_rows


def load_pg(tables):
    # All rows in one PostgreSQL transaction; truncate together to respect FKs.
    with pg() as conn:
        with conn.cursor() as cur:
            cur.execute('TRUNCATE ' + ', '.join('warehouse.' + t for t in COLUMNS))
            for table, columns in COLUMNS.items():
                placeholders = ', '.join(['%s'] * len(columns))
                if tables[table]:
                    cur.executemany(f'INSERT INTO warehouse.{table} ({", ".join(columns)}) '
                                    f'VALUES ({placeholders})', tables[table])


def load_ch(tables):
    # A classroom full rebuild, not a transaction spanning multiple tables.
    with ch() as client:
        for table in reversed(COLUMNS):
            client.command(f'TRUNCATE TABLE warehouse.{table}')
        for table, columns in COLUMNS.items():
            if tables[table]:
                client.insert(table, tables[table], database='warehouse', column_names=list(columns))


def etl():
    payload = lake.read_raw(lake.s3_client())
    rows, quality = transform(lake.decode_records(payload))
    tables = star_schema(rows, quality)
    load_pg(tables)
    try:
        load_ch(tables)
    except Exception:
        print('PostgreSQL snapshot loaded, ClickHouse load failed; rerun make rebuild after fixing it.')
        raise
    print('Loaded the same snapshot into both warehouses:', quality)
    print('Raw SHA-256:', hashlib.sha256(payload).hexdigest())
    print('Dimension and fact rows:', {t: len(v) for t, v in tables.items()})


def show_both(sql, title):
    for engine in ENGINES:
        print(f'\n=== {engine} | {title} ===')
        print(format_table(*query(engine, sql)))


def canonical(rows):
    # PostgreSQL numeric vs ClickHouse float: compare the rounded mart values as numbers.
    return [tuple(Decimal(str(v)).normalize() if isinstance(v, (Decimal, float)) else v
                  for v in row) for row in rows]


def compare():
    for name, sql in QUERIES.items():
        left = query(ENGINES[0], sql)
        right = query(ENGINES[1], sql)
        if left[0] != right[0] or canonical(left[1]) != canonical(right[1]):
            raise AssertionError(f'Warehouse mismatch: {name}')
        print(f'PASS: {name} ({len(left[1])} rows identical)')


def verify(expected):
    compare()
    payload = lake.read_raw(lake.s3_client())
    assert len(lake.decode_records(payload)) == expected + 3, 'unexpected raw record count'
    expected_quality = {'accepted': expected, 'duplicate': 1, 'invalid': 1, 'non_order': 1}
    for engine in ENGINES:
        assert dict(query(engine, QUERIES['quality'])[1]) == expected_quality
        assert query(engine, 'SELECT count(*) FROM warehouse.fact_orders')[1][0][0] == expected
        assert query(engine, 'SELECT sum(orders) FROM marts.sales')[1][0][0] == expected
        assert query(engine, 'SELECT sum(deliveries) FROM marts.delivery')[1][0][0] == expected
        revenue = sum(1000 + 100 * (i % 7) for i in range(expected))
        assert query(engine, 'SELECT sum(revenue_cents) FROM marts.sales')[1][0][0] == revenue
    print('PASS: lake, quality, star schema, revenue, marts and engine equivalence')


def ready():
    for attempt in range(45):
        try:
            lake.ensure_bucket(lake.s3_client())
            for engine in ENGINES:
                query(engine, 'SELECT count(*) FROM marts.sales')
            print('PASS: S3, PostgreSQL and ClickHouse ready')
            return
        except Exception as exc:
            if attempt == 44:
                raise RuntimeError('Services did not become ready') from exc
            sleep(2)


def layout():
    print('PostgreSQL fact heap and total relation (including indexes/TOAST):')
    print(format_table(*query('PostgreSQL', "SELECT pg_relation_size('warehouse.fact_orders') AS heap_bytes, "
                             "pg_total_relation_size('warehouse.fact_orders') AS total_bytes")))
    print('ClickHouse active fact parts, compressed column data and total part bytes:')
    print(format_table(*query('ClickHouse', "SELECT sum(data_compressed_bytes) AS compressed_bytes, "
                             "sum(bytes_on_disk) AS part_bytes FROM system.parts WHERE active "
                             "AND database='warehouse' AND table='fact_orders'")))
    print('ClickHouse per-column storage statistics:')
    print(format_table(*query('ClickHouse', "SELECT name, type, data_compressed_bytes, data_uncompressed_bytes "
                             "FROM system.columns WHERE database='warehouse' AND table='fact_orders' ORDER BY position")))
    print('Physical size metrics include different overheads; they are descriptive, not strictly equivalent.')


def benchmark(repeats):
    if not 1 <= repeats <= 30:
        raise ValueError('repeats must be between 1 and 30')
    sql = 'SELECT day, sum(amount_cents) AS revenue_cents FROM warehouse.fact_orders GROUP BY day ORDER BY day'
    n = query('PostgreSQL', 'SELECT count(*) FROM warehouse.fact_orders')[1][0][0]
    if not n:
        raise ValueError('Load a non-empty snapshot before benchmarking')
    if query('ClickHouse', 'SELECT count(*) FROM warehouse.fact_orders')[1][0][0] != n:
        raise AssertionError('Load matching snapshots before benchmarking')
    expected = canonical(query('PostgreSQL', sql)[1])
    if canonical(query('ClickHouse', sql)[1]) != expected:
        raise AssertionError('Load matching snapshots before benchmarking')
    results = []
    # Reuse connections, warm up, include query execution and fetching but not connection setup.
    with pg() as conn, ch() as client:
        functions = {'PostgreSQL': lambda: conn.execute(sql).fetchall(),
                     'ClickHouse': lambda: client.query(sql).result_rows}
        times = {engine: [] for engine in ENGINES}
        for fn in functions.values():
            fn()
        for i in range(repeats):
            for engine in ENGINES if i % 2 == 0 else reversed(ENGINES):
                start = perf_counter()
                rows = functions[engine]()
                elapsed = (perf_counter() - start) * 1000
                assert canonical(rows) == expected
                times[engine].append(elapsed)
        for engine in ENGINES:
            results.append((engine, n, repeats, f'{median(times[engine]):.3f}'))
    print(format_table(['Engine', 'Fact rows', 'Repeats', 'Median ms'], results))
    print('Warm end-to-end query timings (execution + fetching). No universal speedup claim.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    for action in ('ready', 'ingest', 'list-raw', 'inspect-raw', 'etl', 'rebuild',
                   'quality-report', 'query-warehouse', 'query-dimensions', 'query-marts',
                   'analysis', 'compare', 'layout', 'smoke', 'olap-compare',
                   'star-access-compare', 'star-access-explain',
                   *('olap-' + op for op in olap.OPERATIONS)):
        sub.add_parser(action)
    for action, default in [('generate', 100), ('verify', 6), ('benchmark', 5)]:
        command = sub.add_parser(action)
        command.add_argument('number', type=int, nargs='?', default=default)
        if action == 'generate':
            command.add_argument('--profile', choices=('compact', 'olap'), default='compact')
    args = parser.parse_args()
    a = args.action
    if a == 'generate':
        n = args.number
        if not 1 <= n <= 100000:
            parser.error('COUNT must be between 1 and 100000')
        STAGED.write_text(''.join(json.dumps(r) + '\n' for r in generate(n, args.profile)), encoding='utf-8')
        print(f'Staged {n} orders + 3 test records (profile: {args.profile})')
    elif a == 'ready':
        ready()
    elif a == 'ingest':
        print(f's3://{lake.BUCKET}/{lake.KEY} SHA-256:', lake.ingest(lake.s3_client(), STAGED.read_bytes()))
    elif a == 'list-raw':
        response = lake.s3_client().list_objects_v2(Bucket=lake.BUCKET, Prefix='ftgo/')
        print(format_table(['Key', 'Bytes'], [(o['Key'], o['Size']) for o in response.get('Contents', [])]))
    elif a == 'inspect-raw':
        payload = lake.read_raw(lake.s3_client())
        lines = payload.decode('utf-8').splitlines()
        print('\n'.join(lines[:10]))
        print('records:', len(lines), '| SHA-256:', hashlib.sha256(payload).hexdigest())
    elif a in ('etl', 'rebuild'):
        etl()
    elif a == 'quality-report':
        show_both(QUERIES['quality'], 'Quality')
    elif a == 'query-warehouse':
        show_both(QUERIES['fact_orders'] + ' LIMIT 10', 'Fact orders')
    elif a == 'query-dimensions':
        for name in ('dim_date', 'dim_restaurant', 'dim_customer'):
            show_both(QUERIES[name] + ' LIMIT 10', name)
    elif a == 'query-marts':
        for name in ('sales', 'delivery'):
            show_both(QUERIES[name], name)
    elif a == 'analysis':
        show_both(QUERIES['analysis'], 'Monthly revenue by cuisine')
    elif a == 'compare':
        compare()
    elif a == 'star-access-compare':
        star_access.compare(query, canonical, format_table)
    elif a == 'star-access-explain':
        star_access.explain(query)
    elif a.startswith('olap-'):
        operations = olap.OPERATIONS if a == 'olap-compare' else (a[5:],)
        for operation in operations:
            result = olap.run(operation, query, canonical, format_table, display=a != 'olap-compare')
            if operation == 'cube':
                totals = query('PostgreSQL', 'SELECT count(*), sum(amount_cents) FROM warehouse.fact_orders')[1][0]
                if not totals[0]:
                    raise ValueError('Load a non-empty snapshot before running the cube')
                olap.verify_cube(result, *totals)
    elif a == 'layout':
        layout()
    elif a == 'benchmark':
        benchmark(args.number)
    elif a in ('verify', 'smoke'):
        verify(100 if a == 'smoke' else args.number)


if __name__ == '__main__':
    main()
