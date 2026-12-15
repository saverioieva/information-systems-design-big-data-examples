# Data Storage Patterns — Data Lake, Warehouses and Marts

Run commands from this lab directory unless otherwise indicated.

Standalone lab for [Chapter 7 — Big Data Platforms: Fundamentals and Architecture](../README.md). Follow synthetic FTGO orders from an S3-compatible raw data lake to **two equivalent dimensional data warehouses**, then to sales and delivery data marts. Compare PostgreSQL's row-oriented tables with ClickHouse's column-oriented MergeTree tables using the same data and SQL.

## Learning goals

- Distinguish raw storage, curated analytical storage and domain-specific data marts.
- Inspect semi-structured JSONL on S3 and understand schema-on-read and ETL into schema-on-write targets.
- Design a star schema: grain, facts, measures, dimensions, keys and joins.
- Distinguish logical dimensional modeling from physical row-oriented and column-oriented storage.
- Compare analytical query results, storage statistics and query latency on the two engines.

## Architecture

```mermaid
flowchart LR
    S[FTGO synthetic source] --> F[Staged JSONL]
    F -->|Ingest unchanged| L[(SeaweedFS S3 / raw)]
    L -->|Extract raw records| E[Python ETL / validate and deduplicate]
    E -->|Same facts and dimensions| P[(PostgreSQL / row-oriented)]
    E -->|Same facts and dimensions| C[(ClickHouse / column-oriented)]
    P --> PS[Sales Mart]
    P --> PD[Delivery Mart]
    C --> CS[Sales Mart]
    C --> CD[Delivery Mart]
```

The data lake is independent of both warehouses. Its raw object contains accepted and rejected records, including nested objects and duplicates. The ETL interprets the structure when reading the object, validates and deduplicates the records, and loads the **same snapshot** into both target engines. The two data marts in each database are logical SQL views, not physically duplicated tables. This is ETL **relative to the warehouse targets**, even though raw data is first loaded into the lake.

| Service | Role | Access |
| --- | --- | --- |
| `tools` | Generate source data, ingest to S3, transform and query | Python CLI / Makefile |
| `seaweedfs` | S3-compatible raw data lake (single-node lab instance) | Internal `seaweedfs:8333`; host `http://localhost:8334` |
| `postgres` | Row-oriented dimensional warehouse | Internal `postgres:5432` |
| `clickhouse` | Column-oriented dimensional warehouse, 25.8 release line | Internal `clickhouse:8123`; host [SQL playground](http://localhost:8123/play) |
| `adminer` | PostgreSQL GUI | [Adminer](http://localhost:8090) |

SeaweedFS uses the same version as the later object storage lab but its own Compose project and volume. The host S3 port is 8334, not the shared infrastructure's 8333. The four named volumes persist staged data, raw objects, PostgreSQL and ClickHouse independently. This is a local, single-node exercise, not a distributed warehouse or a production data lake with a catalog and governance.

### Star schema

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_ORDERS : day
    DIM_RESTAURANT ||--o{ FACT_ORDERS : restaurant_id
    DIM_CUSTOMER ||--o{ FACT_ORDERS : customer_id
    DIM_DATE {
        date day PK
        int year
        int month
        int day_of_month
    }
    DIM_RESTAURANT {
        string restaurant_id PK
        string restaurant_name
        string cuisine
    }
    DIM_CUSTOMER {
        string customer_id PK
        string segment
    }
    FACT_ORDERS {
        string order_id PK
        date day FK
        string restaurant_id FK
        string customer_id FK
        int amount_cents
        int delivery_minutes
    }
```

**Grain:** one fact row per accepted order. The order ID identifies that event. A fact is linked to exactly one member of each dimension. Measures include the order amount (integer cents) and the delivery duration (minutes). Revenue is additive; average duration is computed from the underlying observations, not by averaging already aggregated averages.

| Relation | Grain and role |
| --- | --- |
| `warehouse.fact_orders` | One row per order; keys and measures |
| `warehouse.dim_date` | One row per distinct order date; calendar attributes |
| `warehouse.dim_restaurant` | One row per restaurant; name and cuisine |
| `warehouse.dim_customer` | One row per customer; segment |
| `warehouse.quality` | One row per validation outcome |
| `warehouse.orders` | Joined convenience view of the facts and descriptive attributes |
| `marts.sales` | Day and restaurant; order count and revenue |
| `marts.delivery` | Restaurant; count of orders with a delivery duration and average duration |

The diagram expresses **logical** keys and relationships. PostgreSQL enforces primary and foreign keys and nonnegative measures. ClickHouse `ORDER BY` defines the sorting key of MergeTree; it is not a uniqueness constraint and does not enforce foreign keys. The shared ETL enforces uniqueness and dimension consistency before loading either target. Natural keys are sufficient for this static snapshot; surrogate keys and slowly changing dimensions are beyond the scope of this lab.

### Source code

| File | Responsibility |
| --- | --- |
| [`app/model.py`](app/model.py) | Deterministic generator, data quality and star schema construction |
| [`app/lake.py`](app/lake.py) | S3 ingestion and extraction, byte-preserving raw object |
| [`app/main.py`](app/main.py) | Snapshot loads, SQL commands, equivalence checks and benchmark |
| [`sql/init.sql`](sql/init.sql) | PostgreSQL schemas and constrained tables |
| [`sql/clickhouse.sql`](sql/clickhouse.sql) | ClickHouse databases and MergeTree tables |
| [`sql/views.sql`](sql/views.sql) | Shared joined view and two data marts |
| [`sql/analysis.sql`](sql/analysis.sql) | Same dimensional aggregation on both engines |
| [`tests/`](tests/) | Transformation, lake interface and consistency tests |
| [`docker-compose.yml`](docker-compose.yml) | Local services and volumes |

## Quick Demo (10 minutes)

From `data-storage-patterns/`:

```bash
make demo
```

This starts the four services, builds the Python tools, generates six orders, uploads the raw JSONL, loads both warehouses, displays dimensions and facts, queries the marts and verifies the results. Expected: **9 raw records, 6 accepted orders, 1 invalid order, 1 duplicate and 1 non-order record**. Both warehouses contain 6 facts, 5 dates, 3 restaurants and 6 customers. Total revenue is **7500 cents**. A first run requires image downloads. The demo replaces the current synthetic raw object and warehouse snapshots, so use only disposable lab data.

## 1. Generate source data

```bash
make up
make status
make generate COUNT=6
```

The generator writes `/data/staged.jsonl` in a staging volume. Each JSON Lines record is one JSON value on one line. The first valid order is:

```json
{
  "type": "order",
  "order_id": "O00000",
  "restaurant": {"id": "R0", "name": "Restaurant 0", "cuisine": "Italian"},
  "customer_id": "C0",
  "customer_segment": "regular",
  "day": "2026-01-01",
  "amount_cents": 1000,
  "delivery_minutes": 15,
  "source": "FTGO"
}
```

The source also contains an invalid order, a duplicate of the first order and a system log. These records illustrate heterogeneous data and quality issues. Customer and restaurant descriptions are synthetic and stable per identifier.

## 2. Ingest and inspect the Data Lake

```bash
make ingest
make list-raw
make inspect-raw
```

The staged file is uploaded byte-for-byte to `s3://raw/ftgo/orders.jsonl` through the S3 API. The SHA-256 printed at ingestion matches that shown by `inspect-raw` and ETL. No warehouse schema is imposed on the raw object. All nine records remain available, including the invalid order and log. The lake stores a single replaceable source snapshot for this exercise, rather than a versioned historical archive.

You can also use an installed AWS CLI (optional):

```bash
AWS_ACCESS_KEY_ID=lab AWS_SECRET_ACCESS_KEY=lab-secret AWS_DEFAULT_REGION=us-east-1 \
  aws --endpoint-url http://localhost:8334 s3 ls s3://raw/ftgo/
```

A successful ETL never modifies the raw object. Generating new staged data does not alter the lake until `make ingest` runs.

## 3. Transform and load both warehouses

```bash
make etl
make quality-report
make query-dimensions
make query-warehouse
```

Python extracts the raw object using Boto3, selects order records, validates the required fields, converts date strings, rejects conflicting dimension descriptions, and deduplicates by order ID. It creates dimension rows and order facts once, then loads both engines. The raw record is interpreted at read time; the warehouses enforce typed columns at write time.

| Quality outcome | Expected count |
| --- | ---: |
| accepted | 6 |
| duplicate | 1 |
| invalid | 1 |
| non_order | 1 |

The fact table contains (among others) these rows:

| order_id | day | restaurant_id | customer_id | amount_cents | delivery_minutes |
| --- | --- | --- | --- | ---: | ---: |
| O00000 | 2026-01-01 | R0 | C0 | 1000 | 15 |
| O00001 | 2026-01-02 | R1 | C1 | 1100 | 16 |
| O00002 | 2026-01-03 | R2 | C2 | 1200 | 17 |
| O00003 | 2026-01-04 | R0 | C3 | 1300 | 18 |
| O00004 | 2026-01-05 | R1 | C4 | 1400 | 19 |
| O00005 | 2026-01-01 | R2 | C5 | 1500 | 20 |

For example, `R0` appears in two fact rows but only once in `dim_restaurant`. Use the dimension key to recover its name and cuisine. The fact table does not repeat those descriptions.

The PostgreSQL load is transactional. The ClickHouse load truncates and inserts tables in sequence; neither it nor the pair of warehouse loads is a distributed transaction. Do not query or run concurrent ETL jobs while rebuilding the lab snapshot. If one engine fails after the other has loaded, fix the failure, run `make rebuild`, then `make compare`.

## 4. Explore the two storage engines

**PostgreSQL:** open [Adminer](http://localhost:8090), select PostgreSQL and enter:

| Field | Value |
| --- | --- |
| System | PostgreSQL |
| Server | `postgres` |
| Username | `lab` |
| Password | `lab` |
| Database | `analytics` |

Select schema `warehouse` and inspect the fact and dimensions. Run SQL from **SQL command**.

**ClickHouse:** open [SQL playground](http://localhost:8123/play) and use `lab` / `lab` (local lab credentials), or use the native SQL client:

```bash
make ch-client
```

Execute the following queries in either engine:

```sql
SELECT * FROM warehouse.fact_orders ORDER BY order_id;
SELECT * FROM warehouse.dim_restaurant ORDER BY restaurant_id;
SELECT * FROM warehouse.orders ORDER BY order_id;
```

The third query joins facts to the restaurant and customer dimensions through a convenience view. The following explicit star-schema query joins two dimensions and groups by their descriptive attributes:

```sql
SELECT d.year AS year, d.month AS month, r.cuisine AS cuisine,
       COUNT(*) AS orders, SUM(f.amount_cents) AS revenue_cents
FROM warehouse.fact_orders f
JOIN warehouse.dim_date d ON f.day = d.day
JOIN warehouse.dim_restaurant r ON f.restaurant_id = r.restaurant_id
GROUP BY d.year, d.month, r.cuisine
ORDER BY year, month, cuisine;
```

Or execute `make analysis` to see both results side by side in the terminal. The expected January 2026 revenue is Italian 2300, Japanese 2500 and Mediterranean 2700 cents (two orders each).

## 5. Query the Data Marts

```bash
make query-marts
make compare
```

The sales and delivery marts are shared SQL view definitions in both engines:

```sql
SELECT * FROM marts.sales ORDER BY day, restaurant_id;
SELECT * FROM marts.delivery ORDER BY restaurant_id;
```

| Restaurant | Orders | Revenue (cents) | Average delivery (minutes) |
| --- | ---: | ---: | ---: |
| Restaurant 0 | 2 | 2300 | 16.50 |
| Restaurant 1 | 2 | 2500 | 17.50 |
| Restaurant 2 | 2 | 2700 | 18.50 |

The sales mart exposes daily revenue and order volume, while the delivery mart exposes the delivery duration and count by restaurant. Both reuse the same facts rather than storing independent copies. Delivery duration is rounded using decimal arithmetic to avoid different floating-point tie-rounding behavior. `make compare` verifies the complete fact table, dimension tables, quality rows, both marts and the dimensional query across the two engines; it is intended for the lab-sized snapshots.

## 6. Row-oriented versus column-oriented storage

```bash
make generate COUNT=100000
make ingest
make etl
make compare
make layout
make benchmark REPEATS=5
```

`make layout` displays PostgreSQL heap and total relation size, ClickHouse compressed data and part size, and per-column storage statistics. These measurements include different overheads and are not directly interchangeable. ClickHouse MergeTree stores data in sorted column-oriented parts; small parts may use a compact file layout. PostgreSQL heap tables store row tuples and use separate indexes.

`make benchmark` runs the same query on both fact tables:

```sql
SELECT day, SUM(amount_cents) AS revenue_cents
FROM warehouse.fact_orders
GROUP BY day ORDER BY day;
```

The query needs only the `day` and `amount_cents` columns. Column-oriented systems can reduce unnecessary data reads and exploit compression and vectorized computation. The benchmark warms up both connections, alternates query order, checks equal answers and reports median client-observed latency in milliseconds. Connection setup and ETL are excluded. The limit of 100,000 generated orders is a classroom workload, not an industrial-scale benchmark. Cache, sort order, compression, indexes, client protocols and hardware all influence results: **do not infer a universal speedup from this experiment**.

## 7. Rebuild and test

```bash
make rebuild
make compare
make inspect-raw
make test
make smoke
```

Rebuilding replaces both curated snapshots rather than appending duplicates. `make test` executes pure Python and mocked-interface unit tests; `make smoke` requires the running services, replaces the current snapshots with 100 orders and verifies real S3, both warehouses and marts. The smoke check compares all dimension/fact rows, all view results and the expected counts and revenue.

```bash
make down   # retain all current volumes
make reset  # delete this lab's current volumes; destructive
```

### Upgrading from the earlier file-based lab

The new version uses new volumes for the staging area and PostgreSQL star schema, plus separate S3 and ClickHouse volumes. Old `raw_data` and `pg_data` volumes are not migrated or automatically deleted; regenerate the synthetic data with `make demo`. If you want to delete previous disposable volumes, run the **old version's** `make reset` before replacing the folder. Do not remove the shared infrastructure volumes. The lab directory, existing Makefile targets and slide link are unchanged (in particular the `#quick-demo-10-minutes` anchor).

## References

- [SeaweedFS](https://github.com/seaweedfs/seaweedfs)
- [PostgreSQL documentation](https://www.postgresql.org/docs/16/)
- [ClickHouse documentation](https://clickhouse.com/docs)
- [ClickHouse Python integration](https://clickhouse.com/integrations/python)

All exposed ports bind to localhost. Credentials are for disposable classroom environments only.

See [chapter validation notes](../VALIDATION.md) for completed static/unit checks and integration checks still required on a Docker host.
