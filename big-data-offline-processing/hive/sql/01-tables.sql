CREATE DATABASE IF NOT EXISTS ftgo;
CREATE EXTERNAL TABLE IF NOT EXISTS ftgo.orders_csv (
 order_id BIGINT, restaurant_id INT, customer_id INT, order_date STRING,
 amount_cents BIGINT, status STRING, delivery_minutes INT
) ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION 'hdfs://namenode:8020/data/ftgo/orders' TBLPROPERTIES ('skip.header.line.count'='1');
CREATE EXTERNAL TABLE IF NOT EXISTS ftgo.restaurants (
 restaurant_id INT, restaurant_name STRING, city STRING
) ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION 'hdfs://namenode:8020/data/ftgo/restaurants' TBLPROPERTIES ('skip.header.line.count'='1');
