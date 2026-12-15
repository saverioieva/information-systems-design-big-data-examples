CREATE DATABASE IF NOT EXISTS ftgo;
CREATE EXTERNAL TABLE IF NOT EXISTS ftgo.hive_shared_orders (
 order_id BIGINT, restaurant_id INT, customer_id INT, order_date STRING,
 amount_cents BIGINT, status STRING, delivery_minutes INT
) STORED AS PARQUET LOCATION 'hdfs://namenode:8020/curated/hive-shared-orders'
TBLPROPERTIES ('transactional'='false', 'external.table.purge'='false');
INSERT OVERWRITE TABLE ftgo.hive_shared_orders SELECT * FROM ftgo.orders_csv;
