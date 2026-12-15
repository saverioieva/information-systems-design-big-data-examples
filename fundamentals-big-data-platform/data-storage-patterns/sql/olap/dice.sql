WITH order_rows AS (
    SELECT f.day AS day, r.cuisine AS cuisine, c.segment AS segment,
           f.restaurant_id AS restaurant_id, f.amount_cents AS amount_cents
    FROM warehouse.fact_orders f
    JOIN warehouse.dim_restaurant r ON f.restaurant_id = r.restaurant_id
    JOIN warehouse.dim_customer c ON f.customer_id = c.customer_id
    JOIN warehouse.dim_date d ON f.day = d.day
)
SELECT day, cuisine, segment, COUNT(*) AS orders, SUM(amount_cents) AS revenue_cents
FROM order_rows WHERE day IN (CAST('2026-01-02' AS DATE), CAST('2026-01-04' AS DATE))
    AND cuisine IN ('Italian', 'Japanese') AND segment IN ('premium')
GROUP BY day, cuisine, segment;
