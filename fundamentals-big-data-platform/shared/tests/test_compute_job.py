import io
import tempfile
import unittest
from pathlib import Path
from botocore.response import StreamingBody
from scripts.generate import generate
from scripts.compute_job import run, verify_report, REPORT_KEY


class MemoryS3:
    """Test double for object access; no network or local dataset access by job."""
    def __init__(self):
        self.objects = {}

    def get_paginator(self, operation):
        if operation != 'list_objects_v2':
            raise ValueError(operation)
        return self

    def paginate(self, Bucket, Prefix):
        keys = sorted(k for b, k in self.objects if b == Bucket and k.startswith(Prefix))
        # Two keys per page to exercise pagination.
        for i in range(0, len(keys), 2):
            yield {'Contents': [{'Key': k} for k in keys[i:i+2]]}

    def get_object(self, Bucket, Key):
        payload = self.objects[Bucket, Key]
        return {'Body': StreamingBody(io.BytesIO(payload), len(payload))}

    def put_object(self, Bucket, Key, Body, **kwargs):
        self.objects[Bucket, Key] = Body


class ComputeTests(unittest.TestCase):
    def dataset(self, count):
        s3 = MemoryS3()
        with tempfile.TemporaryDirectory() as directory:
            expected = generate(directory, count)
            for path in Path(directory).rglob('*'):
                if path.is_file():
                    s3.objects['raw', str(path.relative_to(directory))] = path.read_bytes()
        # No local data is available when run() executes.
        return s3, expected

    def test_default_and_recreation(self):
        s3, expected = self.dataset(20000)
        self.assertEqual(expected['delivered'], 17966)
        self.assertEqual(expected['delivered_revenue_cents'], 94534435)
        first = run(s3)
        self.assertEqual(verify_report(s3), first)
        payload = s3.objects['reports', REPORT_KEY]
        self.assertEqual(run(s3), first)
        self.assertEqual(s3.objects['reports', REPORT_KEY], payload)

    def test_missing_partition(self):
        s3, _ = self.dataset(101)
        del s3.objects['raw', 'orders/part-003.csv']
        with self.assertRaises(ValueError):
            run(s3)
        self.assertNotIn(('reports', REPORT_KEY), s3.objects)

    def test_tampered_report(self):
        s3, _ = self.dataset(101)
        run(s3)
        s3.objects['reports', REPORT_KEY] = b'restaurant_id,orders,revenue_cents\n1,0,0\n'
        with self.assertRaises(ValueError):
            verify_report(s3)

    def test_small_dataset(self):
        s3, expected = self.dataset(1)
        result = run(s3)
        self.assertEqual(sum(r[1] for r in result), expected['delivered'])
        self.assertEqual(sum(r[2] for r in result), expected['delivered_revenue_cents'])
