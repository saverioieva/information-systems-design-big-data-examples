from datetime import date
from decimal import Decimal
import unittest
from app.console import format_table


class ConsoleTests(unittest.TestCase):
    def test_table(self):
        result = format_table(['day', 'avg', 'value'], [(date(2026, 1, 1), Decimal('12.50'), None)])
        self.assertIn('2026-01-01 | 12.50 | NULL', result)
        self.assertTrue(result.endswith('(1 rows)'))

    def test_empty(self):
        self.assertIn('(0 rows)', format_table(['id', 'amount'], []))
