import json
import unittest
from app.console import compact_json


class ConsoleTests(unittest.TestCase):
    def test_round_trip(self):
        samples = [{}, [], {'empty': [], 'null': None, 'flag': True},
                   {'text': 'quotation " and newline\n and unicode è', 'values': list(range(100))},
                   {'rows': [{'id': i, 'description': 'long value ' * 20} for i in range(5)]},
                   {'pairs': [['key'+str(i), i] for i in range(20)]}]
        for value in samples:
            with self.subTest(value=value):
                self.assertEqual(json.loads(compact_json(value)), value)

    def test_compact_nested_rows(self):
        value = {'mapped': [[['big', 1], ['data', 1]], [['cloud', 1]]],
                 'groups': {'big': [1, 1]}, 'rows': [{'id': 'E1', 'late': False}]}
        rendered = compact_json(value)
        self.assertIn('    [["big", 1], ["data", 1]],', rendered)
        self.assertIn('    {"id": "E1", "late": false}', rendered)
        self.assertEqual(json.loads(rendered), value)
