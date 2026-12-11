from pyspark.sql import SparkSession

def session(name='FTGO Lab',local=False,iceberg=False):
    b=(SparkSession.builder.appName(name).master('local[2]' if local else 'spark://spark-master:7077')
       .config('spark.driver.host','jupyter').config('spark.driver.bindAddress','0.0.0.0')
       .config('spark.executor.memory','1g').config('spark.executor.cores','1')
       .config('spark.sql.shuffle.partitions','4').config('spark.default.parallelism','4')
       .config('spark.hadoop.fs.s3a.endpoint','http://seaweedfs:8333')
       .config('spark.hadoop.fs.s3a.path.style.access','true')
       .config('spark.hadoop.fs.s3a.connection.ssl.enabled','false')
       .config('spark.hadoop.fs.s3a.access.key','lab').config('spark.hadoop.fs.s3a.secret.key','lab-secret')
       .config('spark.hadoop.fs.s3a.aws.credentials.provider','org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider'))
    if iceberg:
        b=(b.config('spark.sql.extensions','org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions')
           .config('spark.sql.catalog.lake','org.apache.iceberg.spark.SparkCatalog')
           .config('spark.sql.catalog.lake.catalog-impl','org.apache.iceberg.jdbc.JdbcCatalog')
           .config('spark.sql.catalog.lake.uri','jdbc:postgresql://catalog-db:5432/iceberg')
           .config('spark.sql.catalog.lake.jdbc.user','iceberg').config('spark.sql.catalog.lake.jdbc.password','iceberg')
           .config('spark.sql.catalog.lake.warehouse','s3://curated/iceberg')
           .config('spark.sql.catalog.lake.io-impl','org.apache.iceberg.aws.s3.S3FileIO')
           .config('spark.sql.catalog.lake.s3.endpoint','http://seaweedfs:8333')
           .config('spark.sql.catalog.lake.s3.path-style-access','true')
           .config('spark.sql.catalog.lake.s3.access-key-id','lab').config('spark.sql.catalog.lake.s3.secret-access-key','lab-secret')
           .config('spark.sql.catalog.lake.client.region','us-east-1'))
    return b.getOrCreate()

def orders(spark,path):
    return spark.read.option('header','true').schema('order_id long, restaurant_id int, customer_id int, order_date date, amount_cents long, status string, delivery_minutes int').csv(path)
