import json
import tempfile
import unittest
from pathlib import Path
from scripts.generate import generate, format_manifest


class ConsoleTests(unittest.TestCase):
    def test_manifest(self):
        with tempfile.TemporaryDirectory() as t:
            manifest = generate(t, 101)
            self.assertEqual(json.loads(format_manifest(manifest)), manifest)
            self.assertEqual(json.loads((Path(t) / 'manifest.json').read_text()), manifest)
            self.assertLess(len(format_manifest(manifest).splitlines()), len(json.dumps(manifest, indent=2).splitlines()))

    def test_s3_listing(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import Mock, patch
        from scripts import s3_tools
        client = Mock()
        client.get_paginator.return_value.paginate.side_effect = [
            [{'Contents': [{'Key': 'orders/part-000.csv', 'Size': 120}]}],
            [{}],
            [{'Contents': [{'Key': 'restaurant-revenue/part-000.csv', 'Size': 42}]}],
        ]
        with patch.object(s3_tools, 'wait_s3', return_value=client), redirect_stdout(StringIO()) as out:
            s3_tools.inspect()
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[0].split(), ['BUCKET', 'BYTES', 'KEY'])
        self.assertEqual(lines[1].split(), ['raw', '120', 'orders/part-000.csv'])
        self.assertEqual(lines[2].split(), ['curated', '-', '(empty)'])
        self.assertEqual(lines[3].split(), ['reports', '42', 'restaurant-revenue/part-000.csv'])
