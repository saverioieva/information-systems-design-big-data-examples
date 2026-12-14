from collections import Counter
from datetime import date
import hashlib
import io
import json
from decimal import Decimal
from unittest import TestCase
from unittest.mock import Mock, patch

from app import lake, main
from app.model import COLUMNS, generate, star_schema, transform


class StarTests(TestCase):
    def test_demo_dimensions_and_facts(self):
        rows, quality = transform(generate(6))
        tables = star_schema(rows, quality)
        self.assertEqual(list(tables), list(COLUMNS))
        self.assertEqual({name: len(data) for name, data in tables.items()},
                         {'dim_date': 5, 'dim_restaurant': 3, 'dim_customer': 6,
                          'fact_orders': 6, 'quality': 4})
        self.assertEqual(tables['dim_date'][0], (date(2026, 1, 1), 2026, 1, 1))
        self.assertEqual(tables['fact_orders'][0], ('O00000', date(2026, 1, 1), 'R0', 'C0', 1000, 15))
        self.assertEqual(sum(f[4] for f in tables['fact_orders']), 7500)
        for name, cols in COLUMNS.items():
            self.assertTrue(all(len(row) == len(cols) for row in tables[name]))

    def test_referential_integrity_and_sales_totals(self):
        rows, quality = transform(generate(100))
        tables = star_schema(rows, quality)
        self.assertEqual(quality['accepted'], 100)
        facts = tables['fact_orders']
        for index, dimension in [(1, 'dim_date'), (2, 'dim_restaurant'), (3, 'dim_customer')]:
            keys = {row[0] for row in tables[dimension]}
            self.assertTrue(all(f[index] in keys for f in facts))
        self.assertEqual(len({f[0] for f in facts}), len(facts))
        totals = Counter()
        for _, _, rid, _, amount, _ in facts:
            totals[rid] += amount
        self.assertEqual(sum(totals.values()), sum(1000 + 100 * (i % 7) for i in range(100)))

    def test_dimension_conflicts_are_invalid(self):
        first = next(generate(1))
        second = dict(first, order_id='O99999', restaurant=dict(first['restaurant'], cuisine='Other'))
        third = dict(first, order_id='O99998', customer_segment='Other')
        rows, quality = transform([first, second, third])
        self.assertEqual(len(rows), 1)
        self.assertEqual(quality['invalid'], 2)
        self.assertEqual(quality['duplicate'], 0)

    def test_quality_zeroes_and_invalid_types(self):
        first = next(generate(1))
        rows, quality = transform([first, dict(first, order_id='bad', amount_cents=True),
                                   dict(first, order_id='bad2', amount_cents=2**31),
                                   dict(first, order_id='bad3', day='1900-01-01'), None])
        self.assertEqual(len(rows), 1)
        self.assertEqual(quality, {'accepted': 1, 'duplicate': 0, 'invalid': 4, 'non_order': 0})

    def test_stable_rebuild(self):
        a = star_schema(*transform(generate(1000)))
        b = star_schema(*transform(generate(1000)))
        self.assertEqual(a, b)

    def test_numeric_comparison(self):
        self.assertEqual(main.canonical([(Decimal('16.50'), 2)]), main.canonical([(16.5, 2)]))
        self.assertNotEqual(main.canonical([(Decimal('16.51'), 2)]), main.canonical([(16.5, 2)]))

    def test_compare_detects_mismatch(self):
        with patch.object(main, 'query', side_effect=[(['reason'], [('accepted',)]), (['reason'], [('invalid',)])]):
            with self.assertRaisesRegex(AssertionError, 'Warehouse mismatch'):
                main.compare()

    def test_etl_sends_same_snapshot_to_both_engines(self):
        payload = ''.join(json.dumps(r) + '\n' for r in generate(6)).encode()
        with patch.object(lake, 's3_client'), patch.object(lake, 'read_raw', return_value=payload), \
             patch.object(main, 'load_pg') as pg, patch.object(main, 'load_ch') as ch, \
             patch('builtins.print'):
            main.etl()
            self.assertEqual(pg.call_args.args[0], ch.call_args.args[0])
            self.assertEqual(len(pg.call_args.args[0]['fact_orders']), 6)


class LakeTests(TestCase):
    def test_ingest_preserves_original_bytes(self):
        payload = b'{"type": "order", "nested": {"x": 1}}\n{"type": "log"}\n'
        s3 = Mock()
        s3.list_buckets.return_value = {'Buckets': []}
        self.assertEqual(lake.ingest(s3, payload), hashlib.sha256(payload).hexdigest())
        s3.create_bucket.assert_called_once_with(Bucket='raw')
        s3.put_object.assert_called_once_with(Bucket='raw', Key='ftgo/orders.jsonl', Body=payload,
                                             ContentType='application/x-ndjson')
        s3.get_object.return_value = {'Body': io.BytesIO(payload)}
        self.assertEqual(lake.read_raw(s3), payload)
        self.assertEqual(lake.decode_records(payload)[0]['nested'], {'x': 1})

    def test_existing_bucket_is_reused(self):
        s3 = Mock()
        s3.list_buckets.return_value = {'Buckets': [{'Name': 'raw'}]}
        lake.ensure_bucket(s3)
        s3.create_bucket.assert_not_called()

    def test_malformed_json_is_not_silently_discarded(self):
        with self.assertRaises(json.JSONDecodeError):
            lake.decode_records(b'{not-json}\n')
