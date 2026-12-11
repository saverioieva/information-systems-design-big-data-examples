import boto3, os, time, argparse, json
from pathlib import Path
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
BUCKETS=('raw','curated','reports')
def client(endpoint=None):
    return boto3.client('s3',endpoint_url=endpoint or os.getenv('S3_ENDPOINT','http://seaweedfs:8333'),region_name='us-east-1',aws_access_key_id='lab',aws_secret_access_key='lab-secret',config=Config(signature_version='s3v4',s3={'addressing_style':'path'},connect_timeout=3,read_timeout=10,retries={'max_attempts':1}))
def wait_s3():
    s=client()
    for _ in range(60):
        try: s.list_buckets();return s
        except (BotoCoreError,ClientError): time.sleep(2)
    raise RuntimeError('S3 not ready after retries; inspect seaweedfs logs')
def buckets(s):
    existing={b['Name'] for b in s.list_buckets()['Buckets']}
    for b in BUCKETS:
        if b not in existing:s.create_bucket(Bucket=b)
def seed():
    s=wait_s3();buckets(s);root=Path('/workspace/datasets')
    for p in root.glob('orders/part-*.csv'): s.upload_file(str(p),'raw',str(p.relative_to(root)))
    for f in ('restaurants.csv','documents.txt','events.log','manifest.json'):s.upload_file(str(root/f),'raw',f)
    print('Seeded raw; curated and reports buckets ready')
def inspect():
    s=wait_s3()
    print(f"{'BUCKET':<10} {'BYTES':>12}  KEY")
    for bucket in BUCKETS:
        found = False
        for page in s.get_paginator('list_objects_v2').paginate(Bucket=bucket):
            for o in page.get('Contents', []):
                found = True
                print(f"{bucket:<10} {o['Size']:>12}  {o['Key']}")
        if not found:
            print(f"{bucket:<10} {'-':>12}  (empty)")
def smoke():
    s=wait_s3();buckets(s);key='lab/smoke.txt';payload=b'big data platform\n'
    s.put_object(Bucket='raw',Key=key,Body=payload,Metadata={'course':'bigdata'})
    assert s.get_object(Bucket='raw',Key=key)['Body'].read()==payload
    assert s.head_object(Bucket='raw',Key=key)['Metadata']['course']=='bigdata'
    s.copy_object(Bucket='reports',Key=key,CopySource={'Bucket':'raw','Key':key})
    assert s.get_object(Bucket='reports',Key=key)['Body'].read()==payload
    s.delete_object(Bucket='raw',Key=key);s.delete_object(Bucket='reports',Key=key)
    print('S3 smoke OK')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['wait','seed','inspect','smoke']);a=p.parse_args();{'wait':lambda:wait_s3(),'seed':seed,'inspect':inspect,'smoke':smoke}[a.action]()
