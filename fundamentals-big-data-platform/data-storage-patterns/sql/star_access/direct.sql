-- Explicit joins against the physical dimensional model.
SELECT d.year AS year, d.month AS month, r.cuisine AS cuisine,
       c.segment AS segment, COUNT(*) AS orders,
       SUM(f.amount_cents) AS revenue_cents
FROM warehouse.fact_orders f
JOIN warehouse.dim_date d ON f.day = d.day
JOIN warehouse.dim_restaurant r ON f.restaurant_id = r.restaurant_id
JOIN warehouse.dim_customer c ON f.customer_id = c.customer_id
GROUP BY d.year, d.month, r.cuisine, c.segment
ORDER BY year, month, cuisine, segment;
