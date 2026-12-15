from collections import Counter, defaultdict
from unittest import TestCase
from unittest.mock import patch
from app import olap, main
from app.model import generate, transform


def expected_cube(n, profile='compact'):
    groups = defaultdict(lambda: [0, 0])
    for row in transform(generate(n, profile))[0]:
        day, cuisine, segment, amount = row[4], row[7], row[8], row[5]
        for mask in range(8):
            key = tuple(None if mask & bit else val for bit, val in zip((4, 2, 1), (day, cuisine, segment))) + (mask,)
            groups[key][0] += 1
            groups[key][1] += amount
    return [key + tuple(value) for key, value in groups.items()]


class OlapTests(TestCase):
    def test_queries_exist_and_native_grouping(self):
        for op in olap.OPERATIONS:
            pg = olap.statement(op, 'PostgreSQL')
            ch = olap.statement(op, 'ClickHouse')
            self.assertIn('warehouse.fact_orders', pg)
            self.assertNotIn('SETTINGS', pg)
            self.assertEqual('group_by_use_nulls = 0' in ch, op in ('rollup', 'cube'))
        self.assertIn('GROUP BY CUBE (day, cuisine, segment)', olap.statement('cube', 'PostgreSQL'))
        self.assertIn('GROUP BY ROLLUP (cuisine, restaurant_id)', olap.statement('rollup', 'PostgreSQL'))

    def test_cube_expected_totals_and_masks(self):
        rows = expected_cube(6)
        result = (['day','cuisine','segment','grouping_mask','orders','revenue_cents'], Counter(rows))
        olap.verify_cube(result, 6, 7500)
        self.assertEqual(len([r for r in rows if r[3] == 0]), 6)
        with self.assertRaises(AssertionError):
            olap.verify_cube(result, 7, 7500)

    def test_compare_unordered_results(self):
        rows = expected_cube(6)
        headers = ['day','cuisine','segment','grouping_mask','orders','revenue_cents']
        with patch.object(main, 'query', side_effect=[(headers, rows), (headers, list(reversed(rows)))]) as q:
            result = olap.run('cube', main.query, main.canonical, main.format_table, display=False)
        self.assertEqual(result[1], Counter(rows))
        self.assertEqual(q.call_count, 2)

    def test_clickhouse_default_keys_normalize_only_omitted_dimensions(self):
        from datetime import date
        rows = [(date(1970, 1, 1), '', '', 7, 6, 7500),
                (date(2026, 1, 1), 'Italian', '', 1, 1, 1000),
                (date(1970, 1, 1), '', '', 0, 1, 1000)]
        self.assertEqual(olap.normalize_subtotal_keys('cube', rows),
                         [(None, None, None, 7, 6, 7500),
                          (date(2026, 1, 1), 'Italian', None, 1, 1, 1000), rows[2]])
        self.assertEqual(olap.normalize_subtotal_keys('rollup', [('Italian', '', 1, 2, 2300)]),
                         [('Italian', None, 1, 2, 2300)])

    def test_compare_rejects_missing_row(self):
        with patch.object(main, 'query', side_effect=[(['orders'], [(1,)]), (['orders'], [])]):
            with self.assertRaisesRegex(AssertionError, 'OLAP mismatch'):
                olap.run('slice', main.query, main.canonical, main.format_table, display=False)

    def test_large_olap_profile(self):
        from app.model import star_schema
        records = list(generate(20000, 'olap'))
        self.assertEqual(len(records), 20003)
        self.assertEqual(records, list(generate(20000, 'olap')))
        rows, quality = transform(records)
        self.assertEqual(quality, {'accepted':20000,'duplicate':1,'invalid':1,'non_order':1})
        tables = star_schema(rows, quality)
        self.assertEqual([len(tables[k]) for k in ('dim_date','dim_restaurant','dim_customer','fact_orders')], [90,12,1000,20000])
        self.assertEqual(len({(r[4],r[1]) for r in rows}), 1080)
        self.assertEqual(sum(r[5] for r in rows), 25999700)
        cube = expected_cube(20000, 'olap')
        self.assertEqual(Counter(r[3] for r in cube), {0:540,1:270,2:180,3:90,4:6,5:3,6:2,7:1})
        olap.verify_cube((['day','cuisine','segment','grouping_mask','orders','revenue_cents'], Counter(cube)), 20000, 25999700)
