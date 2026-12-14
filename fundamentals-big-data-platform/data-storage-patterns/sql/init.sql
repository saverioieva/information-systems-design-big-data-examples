-- PostgreSQL: row-oriented heap tables with enforced PK/FK constraints.
CREATE SCHEMA IF NOT EXISTS warehouse;
CREATE SCHEMA IF NOT EXISTS marts;
CREATE TABLE IF NOT EXISTS warehouse.dim_date (
    day date PRIMARY KEY, year integer NOT NULL, month integer NOT NULL,
    day_of_month integer NOT NULL
);
CREATE TABLE IF NOT EXISTS warehouse.dim_restaurant (
    restaurant_id text PRIMARY KEY, restaurant_name text NOT NULL, cuisine text NOT NULL
);
CREATE TABLE IF NOT EXISTS warehouse.dim_customer (
    customer_id text PRIMARY KEY, segment text NOT NULL
);
CREATE TABLE IF NOT EXISTS warehouse.fact_orders (
    order_id text PRIMARY KEY,
    day date NOT NULL REFERENCES warehouse.dim_date(day),
    restaurant_id text NOT NULL REFERENCES warehouse.dim_restaurant(restaurant_id),
    customer_id text NOT NULL REFERENCES warehouse.dim_customer(customer_id),
    amount_cents integer NOT NULL CHECK(amount_cents >= 0),
    delivery_minutes integer NOT NULL CHECK(delivery_minutes >= 0)
);
CREATE TABLE IF NOT EXISTS warehouse.quality (
    reason text PRIMARY KEY, total integer NOT NULL
);
