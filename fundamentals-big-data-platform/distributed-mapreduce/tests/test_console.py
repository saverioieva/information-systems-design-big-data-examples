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

    def test_wait_prints_changed_progress_and_full_result(self):
        from app import demo
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import StringIO
        pending = {'state': 'mapping', 'mapped': 1, 'map_total': 2, 'reduced': 0, 'reduce_total': 2}
        final = dict(pending, state='complete', mapped=2, reduced=2, result={'big': 3})
        def api(path, data=None, method='GET'):
            return next(states) if method == 'GET' else None
        states = iter([pending, pending, final])
        with patch.object(demo, 'api', side_effect=api), patch.object(demo.time, 'sleep'), redirect_stdout(StringIO()) as out:
            result = demo.wait('example')
        self.assertEqual(result, final)
        self.assertEqual(out.getvalue().count('mapping: map 1/2, reduce 0/2'), 1)
        self.assertEqual(json.loads(out.getvalue()[out.getvalue().index('{'):]), final)
