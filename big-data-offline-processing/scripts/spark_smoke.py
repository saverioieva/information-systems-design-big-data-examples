import argparse,json
from pathlib import Path
from pyspark.sql import functions as F
from scripts.spark_session import session,orders

def main():
    p=argparse.ArgumentParser();p.add_argument('--backend',choices=['hdfs','s3'],default='hdfs');a=p.parse_args();spark=session('Ch8 smoke')
    try:
        root='hdfs://namenode:8020/data/ftgo' if a.backend=='hdfs' else 's3a://raw'
        text=root+'/documents/' if a.backend=='hdfs' else root+'/documents.txt'
        assert dict(spark.sparkContext.textFile(text).flatMap(str.split).map(lambda x:(x.lower(),1)).reduceByKey(lambda x,y:x+y).collect())=={'big':2,'data':4,'cloud':2}
        m=json.loads(Path('/workspace/datasets/manifest.json').read_text());df=orders(spark,root+'/orders/')
        assert df.count()==m['rows'];assert df.filter(F.col('status')=='DELIVERED').agg(F.sum('amount_cents')).first()[0]==m['delivered_revenue_cents']
        out='hdfs://namenode:8020/curated/smoke' if a.backend=='hdfs' else 's3a://curated/smoke'
        df.write.mode('overwrite').partitionBy('order_date').parquet(out)
        assert spark.read.parquet(out).count()==m['rows'];print('Spark smoke OK:',a.backend)
    finally:spark.stop()
if __name__=='__main__':main()
