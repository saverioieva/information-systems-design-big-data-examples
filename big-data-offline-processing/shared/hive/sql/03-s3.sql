CREATE DATABASE IF NOT EXISTS ftgo_s3;
CREATE EXTERNAL TABLE IF NOT EXISTS ftgo_s3.orders_csv (
 order_id BIGINT, restaurant_id INT, customer_id INT, order_date STRING,
 amount_cents BIGINT, status STRING, delivery_minutes INT
) ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION 's3a://raw/orders/' TBLPROPERTIES ('skip.header.line.count'='1');
SET hive.exec.dynamic.partition=true;
SET hive.exec.dynamic.partition.mode=nonstrict;
CREATE EXTERNAL TABLE IF NOT EXISTS ftgo_s3.orders_orc (
 order_id BIGINT, restaurant_id INT, customer_id INT, amount_cents BIGINT,
 status STRING, delivery_minutes INT
) PARTITIONED BY (order_date STRING) STORED AS ORC
LOCATION 's3a://curated/hive-object-storage/orc/' TBLPROPERTIES ('transactional'='false');
CREATE EXTERNAL TABLE IF NOT EXISTS ftgo_s3.orders_parquet (
 order_id BIGINT, restaurant_id INT, customer_id INT, amount_cents BIGINT,
 status STRING, delivery_minutes INT
) PARTITIONED BY (order_date STRING) STORED AS PARQUET
LOCATION 's3a://curated/hive-object-storage/parquet/' TBLPROPERTIES ('transactional'='false');
