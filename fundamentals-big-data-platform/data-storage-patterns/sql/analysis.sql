-- Same dimensional query in both engines: revenue by month and cuisine.
SELECT d.year AS year, d.month AS month, r.cuisine AS cuisine,
       COUNT(*) AS orders, SUM(f.amount_cents) AS revenue_cents
FROM warehouse.fact_orders f
JOIN warehouse.dim_date d ON f.day = d.day
JOIN warehouse.dim_restaurant r ON f.restaurant_id = r.restaurant_id
GROUP BY d.year, d.month, r.cuisine
ORDER BY year, month, cuisine;
