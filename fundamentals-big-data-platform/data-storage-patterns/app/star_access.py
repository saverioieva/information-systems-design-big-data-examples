"""Compare explicit dimensional joins with an ordinary order-grain view."""
from collections import Counter
from pathlib import Path

SQL = Path(__file__).resolve().parents[1] / 'sql' / 'star_access'
EXPECTED_HEADERS = ['year', 'month', 'cuisine', 'segment', 'orders', 'revenue_cents']


def statement(route):
    if route not in ('direct', 'view'):
        raise ValueError(f'Unknown route: {route}')
    return (SQL / f'{route}.sql').read_text().strip().rstrip(';')


def compare(query, canonical, format_table):
    reference = None
    for engine in ('PostgreSQL', 'ClickHouse'):
        totals = query(engine, 'SELECT count(*), sum(amount_cents) FROM warehouse.fact_orders')[1][0]
        if not totals[0]:
            raise ValueError('Load a non-empty snapshot first (make olap-prepare).')
        view_totals = query(engine, 'SELECT count(*), sum(amount_cents) FROM warehouse.orders')[1][0]
        if view_totals != totals:
            raise AssertionError(f'{engine}: view grain or revenue changed')
        left = query(engine, statement('direct'))
        right = query(engine, statement('view'))
        if left[0] != EXPECTED_HEADERS or right[0] != EXPECTED_HEADERS:
            raise AssertionError(f'{engine}: unexpected output columns')
        rows = canonical(left[1])
        counts = Counter(rows)
        if counts != Counter(canonical(right[1])):
            raise AssertionError(f'{engine}: direct and view results differ')
        if (sum(r[4] for r in rows), sum(r[5] for r in rows)) != totals:
            raise AssertionError(f'{engine}: aggregation does not reconcile to facts')
        if reference is not None and counts != reference:
            raise AssertionError('The two warehouse snapshots differ')
        reference = counts
        print(f'\n=== {engine}: explicit joins == ordinary view ===')
        print(format_table(EXPECTED_HEADERS, rows[:30]))
        print(f'PASS: {len(rows)} identical groups, {totals[0]} orders, {totals[1]} cents (all rows compared).')
    return reference


def explain(query):
    # EXPLAIN is a plan inspection, not an execution-time benchmark.
    for engine in ('PostgreSQL', 'ClickHouse'):
        for route in ('direct', 'view'):
            print(f'\n=== {engine} | EXPLAIN {route.upper()} ===')
            _, rows = query(engine, 'EXPLAIN\n' + statement(route))
            for row in rows:
                print(' | '.join(str(v) for v in row))
    print('Inspect scans, joins and aggregation; identical physical plans are not required.')
