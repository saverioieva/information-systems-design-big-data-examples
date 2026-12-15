"""Portable relational test: real SQLite SELECTs, not a live PostgreSQL/ClickHouse test."""
from collections import Counter, defaultdict
from pathlib import Path
import sqlite3
import io
from contextlib import redirect_stdout
from unittest import TestCase
from unittest.mock import Mock

from app import main, star_access
from app.model import COLUMNS, generate, star_schema, transform

SQL = Path(__file__).resolve().parents[1] / 'sql'


class StarAccessTests(TestCase):
    @classmethod
    def setUpClass(cls):
        rows, quality = transform(generate(20000, 'olap'))
        cls.conn = sqlite3.connect(':memory:')
        cls.conn.execute("ATTACH DATABASE ':memory:' AS warehouse")
        # SQLite equivalent physical schema for testing portable SELECT logic.
        for table, cols in COLUMNS.items():
            cls.conn.execute(f"CREATE TABLE warehouse.{table} ({', '.join(cols)})")
        for table, data in star_schema(rows, quality).items():
            values = [tuple(x.isoformat() if hasattr(x, 'isoformat') else x for x in row) for row in data]
            cls.conn.executemany(f"INSERT INTO warehouse.{table} VALUES ({', '.join('?' for _ in COLUMNS[table])})", values)
        view = (SQL/'views.sql').read_text().split(';')[0].replace('CREATE OR REPLACE VIEW', 'CREATE VIEW')
        cls.conn.execute(view)
        expected = defaultdict(lambda: [0,0])
        for row in rows:
            key = row[4].year, row[4].month, row[7], row[8]
            expected[key][0] += 1
            expected[key][1] += row[5]
        cls.expected = Counter(k+tuple(v) for k,v in expected.items())

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def query(self, engine, sql):
        cur = self.conn.execute(sql)
        return [c[0] for c in cur.description], cur.fetchall()

    def test_real_selects_and_order_grain(self):
        self.assertEqual(self.conn.execute('SELECT count(*), count(DISTINCT order_id), sum(amount_cents) FROM warehouse.orders').fetchone(), (20000,20000,25999700))
        self.assertEqual(len(self.expected),18)
        for route in ('direct','view'):
            names, rows = self.query('SQLite', star_access.statement(route))
            self.assertEqual(names,star_access.EXPECTED_HEADERS)
            self.assertEqual(Counter(rows),self.expected)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(star_access.compare(self.query, main.canonical, lambda *_: ''), self.expected)

    def test_comparison_detects_mismatch(self):
        sample = [(2026,1,'Italian','regular',1,1000)]
        headers = star_access.EXPECTED_HEADERS
        query = Mock(side_effect=[([],[(1,1000)]),([],[(1,1000)]),(headers,sample),(headers,[])])
        with self.assertRaisesRegex(AssertionError, 'direct and view results differ'):
            star_access.compare(query, main.canonical, lambda *_: '')

    def test_explain_dispatch(self):
        query = Mock(return_value=(['plan'], [('sample plan',)]))
        with redirect_stdout(io.StringIO()):
            star_access.explain(query)
        self.assertEqual(query.call_count,4)
        self.assertEqual([x.args[0] for x in query.call_args_list], ['PostgreSQL','PostgreSQL','ClickHouse','ClickHouse'])
        self.assertTrue(all(x.args[1].startswith('EXPLAIN\n') for x in query.call_args_list))
