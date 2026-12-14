-- ClickHouse: column-oriented MergeTree tables.
-- ORDER BY defines physical sort order; it does not enforce uniqueness or FK integrity.
CREATE DATABASE IF NOT EXISTS warehouse;
CREATE DATABASE IF NOT EXISTS marts;
CREATE TABLE IF NOT EXISTS warehouse.dim_date (
    day Date, year UInt16, month UInt8, day_of_month UInt8
) ENGINE = MergeTree ORDER BY day;
CREATE TABLE IF NOT EXISTS warehouse.dim_restaurant (
    restaurant_id String, restaurant_name String, cuisine String
) ENGINE = MergeTree ORDER BY restaurant_id;
CREATE TABLE IF NOT EXISTS warehouse.dim_customer (
    customer_id String, segment String
) ENGINE = MergeTree ORDER BY customer_id;
CREATE TABLE IF NOT EXISTS warehouse.fact_orders (
    order_id String, day Date, restaurant_id String, customer_id String,
    amount_cents UInt32, delivery_minutes UInt32
) ENGINE = MergeTree ORDER BY (day, restaurant_id, order_id);
CREATE TABLE IF NOT EXISTS warehouse.quality (
    reason String, total UInt32
) ENGINE = MergeTree ORDER BY reason;
