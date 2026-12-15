"""SQL OLAP on the same dimensional snapshot; no additional OLAP server."""
from collections import Counter
from pathlib import Path

OPERATIONS = ('slice', 'dice', 'rollup', 'drilldown', 'cube', 'pivot')
SQL = Path(__file__).resolve().parents[1] / 'sql' / 'olap'


def statement(operation, engine):
    if operation not in OPERATIONS:
        raise ValueError(f'Unknown OLAP operation: {operation}')
    sql = (SQL / f'{operation}.sql').read_text().strip().rstrip(';')
    # Preserve native ClickHouse default-value subtotal keys. Normalize below
    # using the GROUPING mask; this avoids version-specific interactions between
    # GROUPING and group_by_use_nulls=1.
    if engine == 'ClickHouse' and operation in ('rollup', 'cube'):
        sql += '\nSETTINGS group_by_use_nulls = 0'
    return sql


def normalize_subtotal_keys(operation, rows):
    bits = {'rollup': (2, 1), 'cube': (4, 2, 1)}.get(operation)
    if bits is None:
        return rows
    width = len(bits)
    return [tuple(None if row[width] & bit else row[i]
                  for i, bit in enumerate(bits)) + tuple(row[width:]) for row in rows]


def run(operation, query, canonical, format_table, *, display=True):
    results = []
    for engine in ('PostgreSQL', 'ClickHouse'):
        headers, rows = query(engine, statement(operation, engine))
        rows = canonical(rows)
        if engine == 'ClickHouse':
            rows = normalize_subtotal_keys(operation, rows)
        results.append((headers, Counter(rows)))
        if display:
            # Native SQL does not guarantee row order; sort for display only.
            note = ' (subtotal keys normalized by GROUPING mask)' if engine == 'ClickHouse' and operation in ('cube', 'rollup') else ''
            print(f'\n=== {engine} | {operation.upper()}{note} ===')
            ordered = sorted(rows, key=lambda row: tuple((v is None, str(v)) for v in row))
            # Keep classroom output readable with the larger OLAP profile.
            # The comparison below still uses every row.
            if len(ordered) > 40:
                sample = ordered[:35] + ordered[-5:]
                print(format_table(headers, sample))
                print(f'Showing first 35 and last 5 of {len(ordered)} rows; comparison uses all rows.')
            else:
                print(format_table(headers, ordered))
    if results[0] != results[1]:
        raise AssertionError(f'OLAP mismatch: {operation}')
    headers, counts = results[0]
    print(f'PASS: {operation} ({sum(counts.values())} identical rows)')
    return headers, counts


def verify_cube(result, expected_orders, expected_revenue):
    headers, counts = result
    assert headers == ['day', 'cuisine', 'segment', 'grouping_mask', 'orders', 'revenue_cents']
    rows = list(counts.elements())
    assert {r[3] for r in rows} == set(range(8)), 'Missing grouping levels'
    for mask in range(8):
        group = [r for r in rows if r[3] == mask]
        assert sum(r[4] for r in group) == expected_orders, f'Order total mismatch at mask {mask}'
        assert sum(r[5] for r in group) == expected_revenue, f'Revenue total mismatch at mask {mask}'
        assert all(tuple(x is None for x in r[:3]) == tuple(bool(mask & bit) for bit in (4, 2, 1))
                   for r in group), f'NULL/mask mismatch at mask {mask}'
    assert counts[(None, None, None, 7, expected_orders, expected_revenue)] == 1
    print('PASS: all eight grouping levels reconcile with the fact table')
