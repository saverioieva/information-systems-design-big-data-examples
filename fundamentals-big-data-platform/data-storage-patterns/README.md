# Data Storage Patterns — Data Lake, Warehouse and Marts

This standalone lab accompanies [Chapter 7 — Big Data Platforms: Fundamentals and Architecture](../README.md). It follows synthetic FTGO order data from its original JSON representation to a curated relational dataset and two analytical views. A local Docker volume represents the raw storage layer; PostgreSQL represents the warehouse and domain-specific marts.

## Learning goals

- Distinguish the purpose and organization of a data lake, a data warehouse and a data mart.
- Inspect raw, semi-structured records and compare them with a defined relational schema.
- Understand the extract, transform and load (ETL) workflow, including validation and deduplication.
- Query the same curated dataset from sales and delivery perspectives.
- Observe how retained raw data can be used to rebuild curated data.

## Architecture

```mermaid
flowchart LR
    S[FTGO synthetic source] -->|Generate| F[Staged JSONL]
    F -->|Ingest without transformation| L[(Data Lake / raw JSONL)]
    L -->|Extract| E[Python ETL / validation and normalization]
    E -->|Load snapshot| W[(Warehouse / PostgreSQL)]
    E --> Q[Quality report]
    W --> A[Sales Mart / SQL view]
    W --> B[Delivery Mart / SQL view]
    U[Adminer / SQL client] --> W
    U --> A
    U --> B
```

The raw and staged files are persisted in the `raw_data` volume mounted at `/data` in the `tools` container. The lake keeps the original records, including nested objects and records that do not enter the warehouse. The ETL process reads these files, interprets their structure, validates their contents and inserts accepted rows into PostgreSQL. SQL views provide two domain-specific representations without copying the underlying warehouse rows.

| Component | Role | Access |
| --- | --- | --- |
| `tools` | Generate, ingest, transform, inspect and query data | On-demand Python CLI |
| `raw_data` | Persistent staged and raw JSONL files | `/data` inside `tools` |
| `postgres` | Warehouse tables, quality counts and mart views | Internal `postgres:5432` |
| `adminer` | SQL queries and database exploration | [Adminer](http://localhost:8090) |

### Data model

| Relation | Grain | Fields / measures |
| --- | --- | --- |
| `warehouse.orders` | One row per order | Order ID (primary key), restaurant ID/name, customer ID, day, amount, delivery duration |
| `warehouse.quality` | One row per validation outcome | Reason (primary key), total |
| `marts.sales` | Day and restaurant | Order count, revenue in cents |
| `marts.delivery` | Restaurant | Delivery count, average delivery duration |

The warehouse uses a denormalized order fact table, at the grain of one row per order. The sales mart groups by day and restaurant; the delivery mart groups by restaurant. Both are SQL views, not separately materialized tables. Amounts are represented in integer cents. The synthetic dataset contains order records with delivery durations; the delivery view counts these records, not independently tracked delivery events.

### Source code

| File | Responsibility |
| --- | --- |
| [`app/model.py`](app/model.py) | Deterministic data generator, validation, normalization and deduplication |
| [`app/main.py`](app/main.py) | File ingestion, transactional snapshot ETL and query commands |
| [`sql/init.sql`](sql/init.sql) | Warehouse schema, quality table and mart view definitions |
| [`tests/test_model.py`](tests/test_model.py) | Data quality and reproducibility tests |
| [`docker-compose.yml`](docker-compose.yml) | Services and data volumes |

## Quick Demo (10 minutes)

From `data-storage-patterns/`:

```bash
make demo
```

The command starts PostgreSQL and Adminer, generates six orders and three additional source records, ingests the raw data, executes ETL and prints the warehouse and mart results. Expected: **9 raw records, 6 accepted orders, 1 invalid order, 1 duplicate and 1 non-order record**. The demo verifies that both mart views account for the six accepted orders. It replaces the existing staged, raw and warehouse snapshots, so use only disposable lab data.

## 1. Start the services and generate source data

```bash
make up
make status
make generate COUNT=6
```

The generator creates `/data/staged.jsonl`. JSON Lines (JSONL) stores one JSON object per line. Each valid record describes an order and includes a nested restaurant object, a customer identifier, a date, an amount and delivery duration. The first record is:

```json
{
  "type": "order",
  "order_id": "O00000",
  "restaurant": {"id": "R0", "name": "Restaurant 0"},
  "customer_id": "C0",
  "day": "2026-01-01",
  "amount_cents": 1000,
  "delivery_minutes": 15,
  "source": "FTGO"
}
```

The generator also appends an invalid order with a negative amount and missing fields, a duplicate of the first order, and a system log. These records illustrate heterogeneous raw data and quality issues.

## 2. Ingest and inspect the Data Lake

```bash
make ingest
make inspect-raw
```

`ingest` copies the staged file to `/data/raw/orders.jsonl` without modifying its content. `inspect-raw` prints up to ten records and the total record count. With six orders, all nine records are visible.

Observe the nested `restaurant` object, the additional `source` field, the duplicate `O00000`, the incomplete invalid record and the different schema of the system log. The lake does not impose the warehouse schema during ingestion. The Python transformation interprets records when reading them, illustrating schema-on-read. In a larger platform, the raw layer could be implemented using distributed or object storage; this example uses a persistent local volume.

To inspect the files directly:

```bash
docker compose run --rm tools ls -l /data /data/raw
docker compose run --rm tools cat /data/raw/orders.jsonl
```

## 3. Transform and load the Data Warehouse

```bash
make etl
make quality-report
make query-warehouse
```

The ETL job reads the raw snapshot, selects order records, validates required fields and nonnegative integer measures, converts date strings to dates, flattens restaurant attributes and deduplicates by `order_id`. It replaces the warehouse rows and quality counts in a single PostgreSQL transaction.

The terminal prints SQL results as aligned tables with column headings and a row count. The raw JSONL inspection still shows one source record per line. The expected quality report is:

| reason | total |
| --- | ---: |
| accepted | 6 |
| duplicate | 1 |
| invalid | 1 |
| non_order | 1 |

The warehouse contains the following rows (the customer identifier is also stored):

| order_id | restaurant_id | day | amount_cents | delivery_minutes |
| --- | --- | --- | ---: | ---: |
| O00000 | R0 | 2026-01-01 | 1000 | 15 |
| O00001 | R1 | 2026-01-02 | 1100 | 16 |
| O00002 | R2 | 2026-01-03 | 1200 | 17 |
| O00003 | R0 | 2026-01-04 | 1300 | 18 |
| O00004 | R1 | 2026-01-05 | 1400 | 19 |
| O00005 | R2 | 2026-01-01 | 1500 | 20 |

The warehouse enforces a schema at write time: `order_id` is the primary key, all required columns are non-null, and checks reject negative amounts and delivery durations. The raw file remains unchanged. This is ETL into PostgreSQL because transformation takes place in Python before loading the target table.

## 4. Inspect the warehouse with Adminer

Open [http://localhost:8090](http://localhost:8090) and enter:

| Field | Value |
| --- | --- |
| System | PostgreSQL |
| Server | `postgres` |
| Username | `lab` |
| Password | `lab` |
| Database | `analytics` |

The server name is the Compose service name, not `localhost`, because Adminer runs in a container. Select the `warehouse` schema and inspect `orders` and `quality`. Use **SQL command** to execute:

```sql
SELECT * FROM warehouse.orders ORDER BY order_id;
```

Compare the columns with the original JSON structure. There is one flat row per accepted order; the nested object has become `restaurant_id` and `restaurant_name`. Execute:

```sql
SELECT COUNT(*) AS orders, SUM(amount_cents) AS revenue_cents
FROM warehouse.orders;
```

Expected: `6` orders and `7500` cents of revenue. This is the common analytical base for the two marts.

## 5. Query the Data Marts

```bash
make query-marts
```

The **sales mart** provides order counts and revenue per day and restaurant:

```sql
SELECT * FROM marts.sales ORDER BY day, restaurant_name;
```

The **delivery mart** provides delivery counts and average delivery duration per restaurant:

```sql
SELECT * FROM marts.delivery ORDER BY restaurant_name;
```

Expected delivery results:

| restaurant_name | deliveries | avg_minutes |
| --- | ---: | ---: |
| Restaurant 0 | 2 | 16.50 |
| Restaurant 1 | 2 | 17.50 |
| Restaurant 2 | 2 | 18.50 |

To compare domain-specific measures, execute the following queries in Adminer:

```sql
SELECT restaurant_name, SUM(orders) AS orders,
       SUM(revenue_cents) AS revenue_cents
FROM marts.sales
GROUP BY restaurant_name ORDER BY restaurant_name;
```

```sql
SELECT restaurant_name, deliveries, avg_minutes
FROM marts.delivery ORDER BY restaurant_name;
```

Expected sales revenue by restaurant: `2300`, `2500`, `2700` cents respectively. Both views derive their measures from the same curated rows. Sales users need monetary and volume metrics; delivery users need duration and delivery volume. The domain-specific organization is what makes these views logical data marts.

## 6. Rebuild and compare the results

```bash
make rebuild
make quality-report
make query-marts
make inspect-raw
```

`make rebuild` runs the snapshot ETL again on the current raw file. The same source records produce the same warehouse rows and quality counts. Observe that rebuilding does not append another copy of each order. The raw snapshot still contains nine records, while the warehouse still contains six accepted orders.

To try a larger dataset:

```bash
make generate COUNT=100
make ingest
make etl
make quality-report
make query-marts
```

The lake now contains 103 records, and the curated table contains 100 orders. The quality counts remain one invalid, one duplicate and one non-order. `make query-warehouse` displays at most ten rows; use Adminer and SQL `COUNT(*)` to inspect the full table. Generating new data does not update the lake until ingestion, and ingestion does not update the warehouse until ETL runs.

## Testing and cleanup

```bash
make test
make smoke      # requires running stack; replaces snapshots with a 100-order dataset
make logs
make down
```

The unit tests verify deterministic generation and quality rules. The integration smoke test checks warehouse and mart counts. If SQL tables are missing, inspect PostgreSQL logs and the `sql/init.sql` initialization script; initialization runs when the database volume is first created. `make down` preserves both the raw and database volumes. `make reset` deletes them and allows the lab to be recreated from scratch.

This lab illustrates analytical data organization and ETL with small, local datasets. It does not depend on a distributed warehouse engine, a data catalog or a separate OLAP server.
