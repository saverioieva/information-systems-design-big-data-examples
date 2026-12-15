WITH order_rows AS (
    SELECT f.day AS day, r.cuisine AS cuisine, c.segment AS segment,
           f.restaurant_id AS restaurant_id, f.amount_cents AS amount_cents
    FROM warehouse.fact_orders f
    JOIN warehouse.dim_restaurant r ON f.restaurant_id = r.restaurant_id
    JOIN warehouse.dim_customer c ON f.customer_id = c.customer_id
    JOIN warehouse.dim_date d ON f.day = d.day
)
SELECT cuisine,
       SUM(CASE WHEN segment = 'regular' THEN amount_cents ELSE 0 END) AS regular_cents,
       SUM(CASE WHEN segment = 'premium' THEN amount_cents ELSE 0 END) AS premium_cents,
       SUM(amount_cents) AS revenue_cents
FROM order_rows GROUP BY cuisine;
