import csv
import io
import subprocess
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from scripts.generate import generate

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'


def run(script, text):
    return subprocess.run([sys.executable, str(SCRIPTS / script)], input=text,
                          text=True, capture_output=True, check=True).stdout


class StreamingTests(unittest.TestCase):
    def test_mapper_headers_and_filter(self):
        data = 'order_id,restaurant_id,customer_id,order_date,amount_cents,status,delivery_minutes\n1,2,3,2026-01-01,100,DELIVERED,20\n2,2,3,2026-01-01,200,CANCELLED,0\n'
        self.assertEqual(run('ftgo_mapper.py', data), '2\t100\n')

    def test_combiner_and_reducer(self):
        self.assertEqual(run('ftgo_reducer.py', '1\t10\n1\t20\n2\t30\n'), '1\t30\n2\t30\n')

    def test_generated_dataset(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = generate(tmp, 20000)
            expected = defaultdict(int)
            partials = []
            for path in sorted((Path(tmp)/'orders').glob('*.csv')):
                text = path.read_text()
                for row in csv.DictReader(io.StringIO(text)):
                    if row['status'] == 'DELIVERED':
                        expected[int(row['restaurant_id'])] += int(row['amount_cents'])
                mapped = run('ftgo_mapper.py', text)
                partials.extend(run('ftgo_reducer.py', '\n'.join(sorted(mapped.splitlines()))+'\n').splitlines())
            reduced = run('ftgo_reducer.py', '\n'.join(sorted(partials))+'\n')
            actual = dict(tuple(map(int, line.split('\t'))) for line in reduced.splitlines())
            self.assertEqual(actual, expected)
            self.assertEqual(sum(actual.values()), manifest['delivered_revenue_cents'])
