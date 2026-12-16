from pyspark.sql import SparkSession

def session(name='FTGO Lab',local=False,iceberg=False,hive=False):
    if hive and iceberg:
        raise ValueError("Use separate applications for the shared Hive and Iceberg demos")
    # Catalog and extensions are static session settings. Start a fresh kernel.
    if (hive or iceberg) and SparkSession.getActiveSession() is not None:
        raise RuntimeError("Stop the current Spark application and restart the kernel first")
    b=(SparkSession.builder.appName(name).master('local[2]' if local else 'spark://spark-master:7077')
       .config('spark.driver.host','jupyter').config('spark.driver.bindAddress','0.0.0.0')
       .config('spark.executor.memory','1g').config('spark.executor.cores','1')
       .config('spark.sql.shuffle.partitions','4').config('spark.default.parallelism','4')
       .config('spark.hadoop.fs.s3a.endpoint','http://seaweedfs:8333')
       .config('spark.hadoop.fs.s3a.path.style.access','true')
       .config('spark.hadoop.fs.s3a.endpoint.region','us-east-1')
       .config('spark.hadoop.fs.s3a.committer.name','file')
       .config('spark.sql.sources.commitProtocolClass','org.apache.spark.sql.execution.datasources.SQLHadoopMapReduceCommitProtocol')
       .config('spark.sql.parquet.output.committer.class','org.apache.parquet.hadoop.ParquetOutputCommitter')
       .config('spark.hadoop.fs.s3a.connection.ssl.enabled','false')
       .config('spark.hadoop.fs.s3a.access.key','lab').config('spark.hadoop.fs.s3a.secret.key','lab-secret')
       .config('spark.hadoop.fs.s3a.aws.credentials.provider','org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider'))
    if hive:
        b=(b.config('spark.hadoop.hive.metastore.uris','thrift://metastore:9083')
           .config('spark.sql.hive.metastore.version','4.1.0')
           .config('spark.sql.hive.metastore.jars','maven')
           .config('spark.sql.warehouse.dir','hdfs://namenode:8020/warehouse')
           .enableHiveSupport())
    if iceberg:
        b=(b.config('spark.sql.extensions','org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions')
           .config('spark.sql.catalog.lake','org.apache.iceberg.spark.SparkCatalog')
           .config('spark.sql.catalog.lake.catalog-impl','org.apache.iceberg.jdbc.JdbcCatalog')
           .config('spark.sql.catalog.lake.uri','jdbc:postgresql://catalog-db:5432/iceberg')
           .config('spark.sql.catalog.lake.jdbc.user','iceberg').config('spark.sql.catalog.lake.jdbc.password','iceberg')
           .config('spark.sql.catalog.lake.warehouse','s3a://curated/iceberg')
           .config('spark.sql.catalog.lake.io-impl','org.apache.iceberg.hadoop.HadoopFileIO'))
    return b.getOrCreate()

def orders(spark,path):
    return spark.read.option('header','true').schema('order_id long, restaurant_id int, customer_id int, order_date date, amount_cents long, status string, delivery_minutes int').csv(path)
