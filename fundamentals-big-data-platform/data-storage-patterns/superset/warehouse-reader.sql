-- Local classroom account: read-only permissions on the analytical views and the four dimensional tables.
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bi_reader') THEN
        CREATE ROLE bi_reader LOGIN PASSWORD 'bi-reader';
    END IF;
END $$;
GRANT CONNECT ON DATABASE analytics TO bi_reader;
GRANT USAGE ON SCHEMA warehouse, marts TO bi_reader;
GRANT SELECT ON warehouse.orders, marts.sales, marts.delivery TO bi_reader;
GRANT SELECT ON warehouse.fact_orders, warehouse.dim_date, warehouse.dim_restaurant, warehouse.dim_customer TO bi_reader;
