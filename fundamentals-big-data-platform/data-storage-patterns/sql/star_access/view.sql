-- Same grain, dimensions and measures; joins are hidden by the view.
SELECT year, month, cuisine, segment, COUNT(*) AS orders,
       SUM(amount_cents) AS revenue_cents
FROM warehouse.orders
GROUP BY year, month, cuisine, segment
ORDER BY year, month, cuisine, segment;
