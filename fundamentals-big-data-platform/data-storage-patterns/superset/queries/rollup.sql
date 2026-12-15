SELECT cuisine, restaurant_id,
       GROUPING(cuisine, restaurant_id) AS grouping_mask,
       COUNT(*) AS orders, SUM(amount_cents) AS revenue_cents
FROM warehouse.orders
GROUP BY ROLLUP (cuisine, restaurant_id)
ORDER BY grouping_mask, cuisine, restaurant_id;
