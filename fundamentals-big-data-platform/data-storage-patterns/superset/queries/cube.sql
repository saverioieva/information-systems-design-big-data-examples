SELECT day, cuisine, segment,
       GROUPING(day, cuisine, segment) AS grouping_mask,
       COUNT(*) AS orders, SUM(amount_cents) AS revenue_cents
FROM warehouse.orders
GROUP BY CUBE (day, cuisine, segment)
ORDER BY grouping_mask, day, cuisine, segment;
