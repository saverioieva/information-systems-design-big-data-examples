import json
from pathlib import Path
from pyspark.sql import functions as F
from scripts.spark_session import session, orders

def main():
    spark=session('Decoupled storage and compute')
    try:
        df=orders(spark,'s3a://raw/orders/'); expected=json.loads(Path('/workspace/datasets/manifest.json').read_text())
        assert df.count()==expected['rows']
        result=df.filter(F.col('status')=='DELIVERED').groupBy('restaurant_id').agg(F.count('*').alias('orders'),F.sum('amount_cents').alias('revenue_cents'))
        result.write.mode('overwrite').option('header',True).csv('s3a://reports/restaurant-revenue/')
        saved=spark.read.option('header',True).option('inferSchema',True).csv('s3a://reports/restaurant-revenue/')
        assert saved.agg(F.sum('orders')).first()[0]==expected['delivered']
        assert saved.agg(F.sum('revenue_cents')).first()[0]==expected['delivered_revenue_cents']
        saved.orderBy(F.desc('revenue_cents')).show(10)
        print('Compute job OK; report persists independently of the Spark cluster')
    finally:spark.stop()
if __name__=='__main__':main()
