DROP TABLE IF EXISTS ftgo.orders_orc;
DROP TABLE IF EXISTS ftgo.orders_parquet;
DROP TABLE IF EXISTS ftgo.orders_bucketed;
SET hive.exec.dynamic.partition=true;
SET hive.exec.dynamic.partition.mode=nonstrict;
CREATE TABLE IF NOT EXISTS ftgo.orders_orc (
 order_id BIGINT, restaurant_id INT, customer_id INT, amount_cents BIGINT, status STRING, delivery_minutes INT
) PARTITIONED BY (order_date STRING) STORED AS ORC TBLPROPERTIES ('transactional'='false');
INSERT OVERWRITE TABLE ftgo.orders_orc PARTITION (order_date)
 SELECT order_id,restaurant_id,customer_id,amount_cents,status,delivery_minutes,order_date FROM ftgo.orders_csv;
CREATE TABLE IF NOT EXISTS ftgo.orders_parquet (
 order_id BIGINT, restaurant_id INT, customer_id INT, order_date STRING, amount_cents BIGINT, status STRING, delivery_minutes INT
) STORED AS PARQUET TBLPROPERTIES ('transactional'='false');
INSERT OVERWRITE TABLE ftgo.orders_parquet SELECT * FROM ftgo.orders_csv;
CREATE TABLE IF NOT EXISTS ftgo.orders_bucketed (
 order_id BIGINT, restaurant_id INT, customer_id INT, order_date STRING, amount_cents BIGINT, status STRING, delivery_minutes INT
) CLUSTERED BY (restaurant_id) INTO 4 BUCKETS STORED AS ORC TBLPROPERTIES ('transactional'='false');
INSERT OVERWRITE TABLE ftgo.orders_bucketed SELECT * FROM ftgo.orders_csv;
