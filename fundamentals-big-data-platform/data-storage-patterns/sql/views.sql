-- Identical logical views on both database engines.
CREATE OR REPLACE VIEW warehouse.orders AS
SELECT f.order_id AS order_id, f.restaurant_id AS restaurant_id,
       r.restaurant_name AS restaurant_name, f.customer_id AS customer_id,
       f.day AS day, f.amount_cents AS amount_cents,
       f.delivery_minutes AS delivery_minutes, r.cuisine AS cuisine,
       c.segment AS segment,
       d.year AS year, d.month AS month, d.day_of_month AS day_of_month
FROM warehouse.fact_orders f
JOIN warehouse.dim_restaurant r ON f.restaurant_id = r.restaurant_id
JOIN warehouse.dim_customer c ON f.customer_id = c.customer_id
JOIN warehouse.dim_date d ON f.day = d.day;

CREATE OR REPLACE VIEW marts.sales AS
SELECT f.day AS day, r.restaurant_id AS restaurant_id,
       r.restaurant_name AS restaurant_name, count(*) AS orders,
       sum(f.amount_cents) AS revenue_cents
FROM warehouse.fact_orders f
JOIN warehouse.dim_restaurant r ON f.restaurant_id = r.restaurant_id
GROUP BY f.day, r.restaurant_id, r.restaurant_name;

CREATE OR REPLACE VIEW marts.delivery AS
SELECT r.restaurant_id AS restaurant_id, r.restaurant_name AS restaurant_name,
       count(*) AS deliveries,
       CAST(ROUND(CAST(SUM(f.delivery_minutes) AS DECIMAL(30, 8)) / COUNT(*), 2)
            AS DECIMAL(30, 2)) AS avg_minutes
FROM warehouse.fact_orders f
JOIN warehouse.dim_restaurant r ON f.restaurant_id = r.restaurant_id
GROUP BY r.restaurant_id, r.restaurant_name;
