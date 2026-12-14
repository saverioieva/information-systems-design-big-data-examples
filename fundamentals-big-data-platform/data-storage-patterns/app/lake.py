"""Raw lake: S3-compatible object storage, independent of the warehouses."""
import hashlib
import json
import os
from contextlib import closing

BUCKET = 'raw'
KEY = 'ftgo/orders.jsonl'


def s3_client():
    import boto3
    from botocore.config import Config
    return boto3.client('s3', endpoint_url=os.environ.get('S3_ENDPOINT', 'http://seaweedfs:8333'),
                        config=Config(s3={'addressing_style': 'path'},
                                      connect_timeout=3, read_timeout=30,
                                      retries={'max_attempts': 2}))


def ensure_bucket(s3):
    names = {b['Name'] for b in s3.list_buckets()['Buckets']}
    if BUCKET not in names:
        s3.create_bucket(Bucket=BUCKET)


def ingest(s3, payload):
    ensure_bucket(s3)
    s3.put_object(Bucket=BUCKET, Key=KEY, Body=payload,
                  ContentType='application/x-ndjson')
    return hashlib.sha256(payload).hexdigest()


def read_raw(s3):
    with closing(s3.get_object(Bucket=BUCKET, Key=KEY)['Body']) as body:
        return body.read()


def decode_records(payload):
    """Interpret JSONL only after reading the raw object; malformed JSON fails the ETL."""
    return [json.loads(line) for line in payload.decode('utf-8').splitlines() if line.strip()]
