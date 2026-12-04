CREATE SCHEMA IF NOT EXISTS warehouse;
CREATE SCHEMA IF NOT EXISTS marts;
CREATE TABLE warehouse.orders (
  order_id text PRIMARY KEY, restaurant_id text NOT NULL, restaurant_name text NOT NULL,
  customer_id text NOT NULL, day date NOT NULL, amount_cents integer NOT NULL CHECK(amount_cents>=0),
  delivery_minutes integer NOT NULL CHECK(delivery_minutes>=0)
);
CREATE TABLE warehouse.quality (reason text PRIMARY KEY, total integer NOT NULL);
CREATE VIEW marts.sales AS SELECT day, restaurant_name, count(*) AS orders, sum(amount_cents) AS revenue_cents FROM warehouse.orders GROUP BY day,restaurant_name;
CREATE VIEW marts.delivery AS SELECT restaurant_name, count(*) AS deliveries, round(avg(delivery_minutes),2) AS avg_minutes FROM warehouse.orders GROUP BY restaurant_name;
