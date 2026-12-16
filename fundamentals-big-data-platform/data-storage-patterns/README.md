# Data Storage Patterns — Data Lake, Warehouses and Marts

Run commands from this lab directory unless otherwise indicated.

Standalone lab for [Chapter 7 — Big Data Platforms: Fundamentals and Architecture](../README.md). Follow synthetic FTGO orders from an S3-compatible raw data lake to **two equivalent dimensional data warehouses**, then to sales and delivery data marts. Compare PostgreSQL's row-oriented tables with ClickHouse's column-oriented MergeTree tables using the same data and SQL.

## Learning goals

- Distinguish raw storage, curated analytical storage and domain-specific data marts.
- Inspect semi-structured JSONL on S3 and understand schema-on-read and ETL into schema-on-write targets.
- Design a star schema: grain, facts, measures, dimensions, keys and joins.
- Distinguish logical dimensional modeling from physical row-oriented and column-oriented storage.
- Compare analytical query results, storage statistics and query latency on the two engines.
- Explore native SQL OLAP (slice, dice, roll-up, drill-down, pivot and cube); compare explicit star joins with an ordinary view and visualize the warehouse and marts in Superset.

## Architecture

```mermaid
flowchart TD
    S["FTGO generator: staged.jsonl"] -->|"make ingest: put_object (unchanged bytes)"| L
    subgraph LAKE["Data Lake — SeaweedFS S3"]
        L["raw / ftgo/orders.jsonl<br/>Mixed JSONL records: orders, duplicates, invalid orders, logs"]
    end
    L -->|"make etl: get_object"| R["Python: decode_records + transform<br/>Schema-on-read: parse, validate, deduplicate"]
    R --> T["star_schema: one shared set of typed facts,<br/>dimensions and quality counts"]
    subgraph PG["PostgreSQL — database analytics"]
        P["warehouse schema<br/>Row-oriented star tables"]
        PS["marts.sales"]
        PD["marts.delivery"]
        P --> PS
        P --> PD
    end
    subgraph CH["ClickHouse"]
        C["warehouse database<br/>Column-oriented MergeTree star tables"]
        CS["marts.sales"]
        CD["marts.delivery"]
        C --> CS
        C --> CD
    end
    T -->|"Schema-on-write: load_pg"| P
    T -->|"Schema-on-write: load_ch"| C
```

The lake, warehouses and marts have different responsibilities. The two warehouses are **parallel alternative implementations**, not successive processing stages: the same transformed snapshot is loaded into both. Each has its own pair of marts, implemented as ordinary SQL views over its own warehouse. The arrows from warehouse to mart represent logical query dependencies, not an additional data-copying step.

| Layer | What is stored or exposed | When the analytical schema is applied |
| --- | --- | --- |
| Data Lake | Original JSONL bytes in `s3://raw/ftgo/orders.jsonl` | At extraction and interpretation by the consumer (schema-on-read) |
| ETL | Temporary Python records and lists of dimension/fact rows | Parsing, validation, conversion, deduplication and dimensional mapping |
| Data Warehouse | Persistent typed tables in PostgreSQL and ClickHouse | Target tables are defined before inserting rows (schema-on-write) |
| Data Marts | Logical SQL views with fixed output columns and business-specific aggregations | View definitions describe the query schema; results are computed when queried |

This is ETL **relative to the warehouse targets**, even though source bytes are first loaded into the lake. No separate database server, storage volume or materialized table is created for the marts.

| Service | Role | Access |
| --- | --- | --- |
| `tools` | Generate source data, ingest to S3, transform and query | Python CLI / Makefile |
| `seaweedfs` | S3-compatible raw data lake (single-node lab instance) | Internal `seaweedfs:8333`; host `http://localhost:8334` |
| `postgres` | Row-oriented dimensional warehouse | Internal `postgres:5432` |
| `clickhouse` | Column-oriented dimensional warehouse, 25.8 release line | Internal `clickhouse:8123`; host [SQL playground](http://localhost:8123/play) |
| `adminer` | PostgreSQL GUI | [Adminer](http://localhost:8090) |
| `superset-meta` | Separate PostgreSQL database for BI metadata | Internal `superset-meta:5432` |
| `superset` | Dashboards, Explore and SQL Lab | [Superset](http://localhost:8089) |

SeaweedFS uses the same version as the later object storage lab but its own Compose project and volume. The host S3 port is 8334, not the shared infrastructure's 8333. The five named volumes persist staged data, raw objects, PostgreSQL, ClickHouse and Superset metadata independently. This is a local, single-node exercise, not a distributed warehouse or a production data lake with a catalog and governance.

### Data Lake: object layout and source record structure

```text
SeaweedFS (S3-compatible object storage)
└── bucket: raw
    └── object key: ftgo/orders.jsonl
        ├── line 1: valid order O00000
        ├── ...   : other valid orders
        ├── line 7: invalid order (missing fields, negative amount)
        ├── line 8: duplicate order O00000
        └── line 9: system log
```

This is the expected layout for `COUNT=6`. `ftgo/` is a key prefix, not a relational schema or a physical directory requirement. The lake stores a **single object**, not one object per order. The generator produces JSON objects with the following shape for valid orders; other records need not conform to it.

| Source JSON path | Meaning / expected type for a valid order |
| --- | --- |
| `type` | String discriminator; only `order` records are selected |
| `order_id` | String order identifier |
| `restaurant.id`, `restaurant.name`, `restaurant.cuisine` | Nested restaurant description (strings) |
| `customer_id`, `customer_segment` | Customer identifier and segment (strings) |
| `day` | ISO date string, converted to a Python `date` |
| `amount_cents`, `delivery_minutes` | Nonnegative integer measures |
| `source` | Source label; not used in the warehouse mapping |

For example, the invalid order `{"type":"order","order_id":"invalid","amount_cents":-1}` and the log `{"type":"system_log","message":"kitchen healthy"}` can coexist with complete orders in the same object. JSON is a serialization format; it does not by itself impose the order schema. The source schema above is a description of the producer's valid records, not an S3 constraint.

### Data Warehouse: logical Star Schema

The fact table is the center of the star. The dimensions describe the date, restaurant and customer of each accepted order. The same logical model is implemented independently in both engines.

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_ORDERS : "day"
    DIM_RESTAURANT ||--o{ FACT_ORDERS : "restaurant_id"
    DIM_CUSTOMER ||--o{ FACT_ORDERS : "customer_id"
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

**Grain:** one fact row per accepted order. Each fact references exactly one member of each dimension; a dimension member can be referenced by many facts. `order_id` is the logical fact key. The natural dimension keys (`day`, `restaurant_id`, `customer_id`) are sufficient for this static snapshot; surrogate keys and slowly changing dimensions are beyond the scope of this lab.

**Measures:** `amount_cents` is additive across orders; `delivery_minutes` is a duration that can be summed or averaged. The mean is derived from the underlying observations (sum divided by count), not from an unweighted average of previously aggregated averages. Order count is derived with `COUNT(*)`. No monetary floating-point conversion is required.

#### From source record to dimensional rows

```mermaid
flowchart LR
    O["Raw order O00000<br/>Nested restaurant + customer + date + measures"]
    O --> D["dim_date<br/>2026-01-01, 2026, 1, 1"]
    O --> R["dim_restaurant<br/>R0, Restaurant 0, Italian"]
    O --> C["dim_customer<br/>C0, regular"]
    O --> F["fact_orders<br/>O00000, 2026-01-01, R0, C0, 1000, 15"]
    F -. "day" .-> D
    F -. "restaurant_id" .-> R
    F -. "customer_id" .-> C
```

Solid arrows represent the ETL mapping; dashed arrows represent logical fact-to-dimension references. A source order contributes a fact and creates or reuses its dimension members. `restaurant.name` and `restaurant.cuisine` are not repeated in each fact. Calendar attributes are derived from `day`; `customer_segment` becomes `dim_customer.segment`; `type` and `source` are not stored in the star tables. Repeated dimension identifiers with the same description reuse a dimension member. Conflicting descriptions for an identifier are rejected by the ETL for this snapshot.

#### Physical table definitions

| Table | Columns (PostgreSQL / ClickHouse types) | Logical key / role |
| --- | --- | --- |
| `warehouse.dim_date` | `day` (date / Date); `year` (integer / UInt16); `month`, `day_of_month` (integer / UInt8) | `day` |
| `warehouse.dim_restaurant` | `restaurant_id`, `restaurant_name`, `cuisine` (text / String) | `restaurant_id` |
| `warehouse.dim_customer` | `customer_id`, `segment` (text / String) | `customer_id` |
| `warehouse.fact_orders` | `order_id`, `restaurant_id`, `customer_id` (text / String); `day` (date / Date); `amount_cents`, `delivery_minutes` (integer / UInt32) | `order_id`; three dimension references |
| `warehouse.quality` | `reason` (text / String); `total` (integer / UInt32) | `reason`; ETL quality counts, not a dimension |

The SQL definitions are in [`sql/init.sql`](sql/init.sql) (PostgreSQL) and [`sql/clickhouse.sql`](sql/clickhouse.sql) (ClickHouse). In PostgreSQL, `warehouse` and `marts` are schemas in database `analytics`; in ClickHouse they are databases. PostgreSQL uses row-oriented heap tables and enforces PK, FK, NOT NULL and the nonnegative measure checks in the DDL. ClickHouse uses column-oriented MergeTree tables with non-Nullable columns and typed values. Its fact table is sorted by `(day, restaurant_id, order_id)`; dimensions are sorted by their natural keys. ClickHouse `ORDER BY` is not a uniqueness constraint and does not enforce foreign keys. The diagram expresses **logical** keys and relationships; the shared ETL is responsible for uniqueness and dimension consistency for both targets.

The separate `warehouse.quality` table records the number of accepted, duplicate, invalid and non-order records. The convenience view `warehouse.orders` joins the fact table to all three dimensions, exposing calendar, restaurant and customer attributes at the original order grain; it is not an additional fact table.

### Data Marts: business-oriented view schemas

```mermaid
flowchart LR
    F["warehouse.fact_orders<br/>day, restaurant_id, amount_cents, delivery_minutes"]
    R["warehouse.dim_restaurant<br/>restaurant_id, restaurant_name"]
    F --> S["marts.sales<br/>JOIN + GROUP BY day, restaurant"]
    R --> S
    F --> D["marts.delivery<br/>JOIN + GROUP BY restaurant"]
    R --> D
    S --> SO["day, restaurant_id, restaurant_name,<br/>orders, revenue_cents"]
    D --> DO["restaurant_id, restaurant_name,<br/>deliveries, avg_minutes"]
```

Both views are defined in [`sql/views.sql`](sql/views.sql) and created in each engine at initialization. The diagram shows the columns relevant to the two marts, not every column of the input tables. Neither mart joins `dim_date` or `dim_customer`: the date key in the fact is sufficient for the sales grain, and customer attributes are not used in either view.

| View | Grain | Output columns and measures |
| --- | --- | --- |
| `marts.sales` | One row per day and restaurant | `day`, `restaurant_id`, `restaurant_name`, `orders` = `COUNT(*)`, `revenue_cents` = `SUM(amount_cents)` |
| `marts.delivery` | One row per restaurant | `restaurant_id`, `restaurant_name`, `deliveries` = `COUNT(*)`, `avg_minutes` = rounded `SUM(delivery_minutes) / COUNT(*)` (decimal, two places) |

All accepted orders have a valid duration; `deliveries` counts those orders, not independent delivery events. There is no separate delivery event source or status filter in this lab. The views have fixed logical schemas; aggregate result types can differ between engines. They are **not materialized views**: querying a mart executes its joins and aggregation over the current warehouse snapshot. No ETL writes rows to the marts.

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

This runs the complete demonstration: starts the storage services, builds the Python tools, generates 20,000 orders using the OLAP profile, uploads raw JSONL to S3, loads both warehouses, verifies facts and marts, compares native OLAP and direct/view access, generates the Superset import bundle, initializes BI and runs the integration smoke check. The default snapshot has 20,003 raw records and 25,999,700 revenue cents. After success, open [Multidimensional Analysis](http://localhost:8089/superset/dashboard/ftgo-analytics/) or [Business Reporting](http://localhost:8089/superset/dashboard/ftgo-business-reporting/) (admin / admin). Use `make demo OLAP_COUNT=50000` for a larger snapshot (up to 100,000 orders).

For the original small walkthrough without starting BI, run:

```bash
make demo-small
```

This starts the four core services, builds the Python tools, generates six orders, uploads the raw JSONL, loads both warehouses, displays dimensions and facts, queries the marts and verifies the results. Expected: **9 raw records, 6 accepted orders, 1 invalid order, 1 duplicate and 1 non-order record**. Both warehouses contain 6 facts, 5 dates, 3 restaurants and 6 customers. Total revenue is **7500 cents**. A first run requires image downloads. Both demos replace the current synthetic raw object and warehouse snapshots, so use only disposable lab data. They do not delete volumes. `make up` alone starts the complete stack without changing the data; `make up-core` starts only the core services (it does not stop BI if it is already running).

## 1. Generate source data

For a staged SQL-only walkthrough, use:

```bash
make up-core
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

### Where schema-on-read and schema-on-write actually occur

Follow the boundary in the running lab, rather than treating the two terms as properties of file formats.

| Step | Evidence in the implementation | Interpretation |
| --- | --- | --- |
| `make ingest` | [`app/lake.py`](app/lake.py): `ingest()` calls `put_object(..., Body=payload)` | Raw bytes are stored without checking order fields, their types or their relationships. This is the deferred-schema storage step, not the read-time interpretation itself. |
| `make inspect-raw` | [`app/main.py`](app/main.py): `inspect-raw` reads and prints the raw lines | Observe the retained source records and SHA-256; printing raw bytes is not schema inference or order validation. |
| `make etl` (extract/transform) | [`app/lake.py`](app/lake.py): `read_raw()` and `decode_records()`; [`app/model.py`](app/model.py): `transform()` and `star_schema()` | **Schema-on-read:** Python interprets the raw JSONL using explicit application rules, selects orders, validates fields and converts them into typed dimensional rows. No automatic schema inference is required. |
| `make up` (initialization), then `make etl` (load) | [`sql/init.sql`](sql/init.sql), [`sql/clickhouse.sql`](sql/clickhouse.sql), [`app/main.py`](app/main.py): `load_pg()` and `load_ch()` | **Schema-on-write:** target columns and types are defined before the load, and typed rows are inserted into the existing tables. PostgreSQL also checks relational constraints; ClickHouse does not enforce the logical PK/FK constraints. |
| `make query-marts` | [`sql/views.sql`](sql/views.sql) | Query-time aggregation over already structured tables. This is not the lake's schema-on-read mechanism. |

The following excerpts are from the actual implementation (some surrounding lines omitted):

```python
# app/lake.py: ingestion does not parse the payload
s3.put_object(Bucket=BUCKET, Key=KEY, Body=payload,
              ContentType='application/x-ndjson')
```

```python
# app/main.py: ETL, where source interpretation precedes the typed load
payload = lake.read_raw(lake.s3_client())
rows, quality = transform(lake.decode_records(payload))
tables = star_schema(rows, quality)
load_pg(tables)
# load_ch(tables) follows, inside error handling
```

`decode_records()` parses each nonblank JSONL line with `json.loads()`. `transform()` then checks the order record structure, required attributes, date range, integer measures and consistent dimension descriptions; it also removes repeated accepted order IDs. Syntactically malformed JSON is a different case: decoding raises an error and the ETL stops before loading either warehouse. The synthetic invalid order is well-formed JSON but fails business validation.

Compare this with the predeclared PostgreSQL fact schema (from `sql/init.sql`):

```sql
CREATE TABLE IF NOT EXISTS warehouse.fact_orders (
    order_id text PRIMARY KEY,
    day date NOT NULL REFERENCES warehouse.dim_date(day),
    restaurant_id text NOT NULL REFERENCES warehouse.dim_restaurant(restaurant_id),
    customer_id text NOT NULL REFERENCES warehouse.dim_customer(customer_id),
    amount_cents integer NOT NULL CHECK(amount_cents >= 0),
    delivery_minutes integer NOT NULL CHECK(delivery_minutes >= 0)
);
```

**Classroom observation:** after `make generate COUNT=6`, `make ingest` and `make inspect-raw`, note the nine raw records and the SHA-256. Run the ETL and the quality report in the next section: only six rows become facts, while the other three are counted as one duplicate, one invalid order and one non-order record. Run `make inspect-raw` again: all nine records and the same SHA-256 must remain. Then inspect the DDL or the table definitions in Adminer / ClickHouse. This demonstrates that source interpretation happens when reading the lake, whereas the warehouse has a predefined schema for writes. The rejection of bad source records is done by the ETL before insertion; it is not evidence that the database rejected those particular records.

The lake could also impose a schema at ingestion, and a warehouse can support flexible types; these terms describe the design choices demonstrated by this particular implementation, not universal restrictions of S3, JSON or SQL databases.

## 3. Transform and load both warehouses

```bash
make etl
make quality-report
make query-dimensions
make query-warehouse
```

Python extracts the raw object using Boto3, selects order records, validates the required fields, converts date strings, rejects conflicting dimension descriptions, and deduplicates by order ID. It creates dimension rows and order facts once, then loads both engines. The read-time interpretation and the predefined target schemas are the two boundaries documented above.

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

The third query exposes facts and all three dimensions through a convenience view. The following explicit star-schema query joins two dimensions and groups by their descriptive attributes:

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

The table above summarizes both marts by restaurant for the six-order demo; it is **not** the direct output of `marts.sales`, whose grain is day and restaurant. For example, the actual sales rows for `R0` are:

| day | restaurant_id | restaurant_name | orders | revenue_cents |
| --- | --- | --- | ---: | ---: |
| 2026-01-01 | R0 | Restaurant 0 | 1 | 1000 |
| 2026-01-04 | R0 | Restaurant 0 | 1 | 1300 |

The corresponding delivery view row is:

| restaurant_id | restaurant_name | deliveries | avg_minutes |
| --- | --- | ---: | ---: |
| R0 | Restaurant 0 | 2 | 16.50 |

The sales mart exposes daily revenue and order volume, while the delivery mart exposes average duration and count by restaurant. Both reuse the same facts rather than storing independent copies. Delivery duration is rounded using decimal arithmetic to avoid different floating-point tie-rounding behavior. `make compare` verifies the complete fact table, dimension tables, quality rows, both marts and the dimensional query across the two engines; it is intended for the lab-sized snapshots.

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

Rebuilding replaces both curated snapshots rather than appending duplicates. `make test` executes pure Python and mocked-interface unit tests; `make smoke` requires the running services, replaces the current snapshots with 100 orders and verifies real S3, both warehouses and marts. The smoke check compares all dimension/fact rows, all view results and the expected counts and revenue, then runs the six native OLAP comparisons. Superset is not required for these checks; use `make up-core` for SQL-only work.

```bash
make down   # retain all current volumes
make reset  # delete this lab's current volumes; destructive
```

### Upgrading from the earlier file-based lab

The new version uses new volumes for the staging area and PostgreSQL star schema, plus separate S3 and ClickHouse volumes. Old `raw_data` and `pg_data` volumes are not migrated or automatically deleted; regenerate the synthetic data with `make demo`. If you want to delete previous disposable volumes, run the **old version's** `make reset` before replacing the folder. Do not remove the shared infrastructure volumes. The lab directory, existing Makefile targets and slide link are unchanged (in particular the `#quick-demo-10-minutes` anchor).

## 8. OLAP and multidimensional analysis (10–15 minutes)

**OLAP (Online Analytical Processing)** explores measures across business dimensions. The warehouse already has the required facts and dimensions: order count (`COUNT(*)`), revenue (`SUM(amount_cents)`) and delivery duration; time (`dim_date`), restaurant/cuisine (`dim_restaurant`) and customer segment (`dim_customer`). A **logical cube** organizes a measure by combinations of dimension values. It is not necessarily a separate stored object.

For the live OLAP and BI demonstration, load the larger deterministic profile. Run after `make up-core` (or after the introductory `make demo-small`). If `make demo` already loaded the OLAP snapshot, skip this preparation:

```bash
make olap-prepare                       # 20,000 accepted orders by default
# Optional: make olap-prepare OLAP_COUNT=100000
```

This target generates, ingests, loads and verifies the same snapshot in both warehouses, replacing the previous raw object and curated tables. The `olap` profile uses a fixed random seed (42) to distribute orders across 90 dates (January–March 2026), 12 restaurants (four per cuisine), 1,000 customers and two customer segments. The default snapshot contains 20,003 raw records, 20,000 accepted orders, one invalid order, one duplicate and one non-order record. These figures are reference values computed by the Python generator/ETL, not measured database results. The compact six-order example below remains unchanged for illustrating individual cells.

### 8.1 Logical cube and basic OLAP operations

![Logical FTGO cube represented as two customer-segment slices](docs/olap-cube-slices.svg)

*Figure: actual values computed from the six-order generator. Each 2D panel fixes the customer segment. Cuisine and day form the remaining axes. Blank cells have no matching fact. The two slices contain 3,600 and 3,900 cents, respectively; the grand total is 7,500 cents.*

| Operation | FTGO example | Native SQL |
|---|---|---|
| Slice | Fix the premium segment; inspect revenue by day and cuisine | `WHERE segment = 'premium'` |
| Dice | Restrict days, cuisines and segments to selected sets | Several `WHERE ... IN (...)` filters |
| Roll-up | Restaurant-level revenue → cuisine subtotal → grand total | `GROUP BY ROLLUP (cuisine, restaurant_id)` |
| Drill-down | From cuisine/restaurant totals to their daily breakdown | Add `day` to `GROUP BY` |
| Pivot | Show regular and premium revenue as columns, cuisine as rows | Conditional aggregation (`SUM(CASE ... END)`) |
| Cube | Compute every subset of day, cuisine and segment | `GROUP BY CUBE (day, cuisine, segment)` |

```bash
make olap-slice
make olap-dice
make olap-rollup
make olap-drilldown
make olap-pivot
make olap-cube
make olap-compare
```

Each target executes its SQL on PostgreSQL **and** ClickHouse and compares the complete result as an unordered multiset (including subtotal keys normalized using `GROUPING()`). `olap-compare` runs all six checks without printing the result tables. Use [the SQL files](sql/olap/) to inspect or execute the queries in Adminer or the ClickHouse SQL console. The live OLAP profile has four restaurants per cuisine, so roll-up produces genuinely coarser cuisine totals; drill-down adds day-level detail. Terminal output shows a sample of at most 40 rows (first 35 and last 5) for large results, but the comparison checks every row. The complete result is available by executing the corresponding SQL file.

### 8.2 SQL CUBE and ROLLUP

The [cube query](sql/olap/cube.sql) first joins the fact table with the three dimensions to obtain `day`, `cuisine`, `segment` and `amount_cents`. The aggregation is native SQL on both DBMSs:

```sql
SELECT day, cuisine, segment,
       GROUPING(day, cuisine, segment) AS grouping_mask,
       COUNT(*) AS orders,
       SUM(amount_cents) AS revenue_cents
FROM order_rows  -- CTE defined in the complete query
GROUP BY CUBE (day, cuisine, segment);
```

![The eight grouping sets and their aggregation relationships](docs/olap-cube-lattice.svg)

`CUBE` creates all 2^3 = 8 grouping sets, including the empty set `()` (grand total); each set can produce multiple rows. `ROLLUP` creates only the ordered prefixes of its arguments (plus the grand total). The [roll-up query](sql/olap/rollup.sql) uses two attributes and therefore has three grouping sets.

| Mask | Grouping set | Interpretation |
|---:|---|---|
| 0 | day, cuisine, segment | Detailed cube cells |
| 1 | day, cuisine | All segments |
| 2 | day, segment | All cuisines |
| 3 | day | Daily totals |
| 4 | cuisine, segment | All days |
| 5 | cuisine | Cuisine totals |
| 6 | segment | Segment totals |
| 7 | () | Grand total |

`GROUPING()` sets a bit when its attribute is omitted from a grouping set (rightmost argument is the least significant bit). PostgreSQL represents omitted keys as `NULL`; ClickHouse is explicitly run with `SETTINGS group_by_use_nulls = 0` for `CUBE` and `ROLLUP`, which preserves its native default values (e.g., an empty string). The Python comparison uses the `GROUPING()` mask to replace **only omitted keys** with `NULL` before displaying and comparing rows. Real dimension values are never inferred from default values. This query-level setting avoids version-specific interactions between `GROUPING()` and `group_by_use_nulls = 1` (see [ClickHouse issue #77545](https://github.com/ClickHouse/ClickHouse/issues/77545)). When running the SQL manually in ClickHouse, inspect the mask rather than assuming an empty string is a subtotal.

For the six-order illustration, the Python reference calculation predicts 35 result rows, including six detail groups, and the grand-total row `(NULL, NULL, NULL, 7, 6, 7500)`. The default live 20,000-order profile instead has 1,092 result rows: 540 detailed cells, 270 day/cuisine groups, 180 day/segment groups, 90 day totals, 6 cuisine/segment groups, 3 cuisine totals, 2 segment totals and 1 grand total. Its expected grand-total row is `(NULL, NULL, NULL, 7, 20000, 25999700)`. `make olap-cube` verifies all eight masks, checks each level's count and revenue against the fact table, and compares both engines. **Never sum the entire cube output**: each fact contributes to every grouping set. Select one mask before aggregating cube rows. Revenue and order count are additive; an average delivery time must be recomputed from sums and counts rather than averaging averages.

This is **ROLAP**: relational/SQL aggregation over a star schema, computed on demand. No persistent multidimensional MOLAP cube is created by `GROUP BY CUBE`. Precomputed summaries are a separate design choice (e.g., materialized views), not a requirement for OLAP.

## 9. Optional Business Intelligence — Apache Superset

Superset is the visualization and exploration layer, not a separate OLAP execution engine. It sends SQL queries to PostgreSQL and renders the results. ClickHouse remains available for the same native OLAP SQL experiments in Section 8; it is not connected to Superset in this lab.

The two dashboards deliberately use **different data grains**. The first uses the detailed warehouse view, while the second uses the two logically aggregated data marts. All three are non-materialized SQL views over the same star schema.

```mermaid
flowchart LR
    L[FTGO raw JSONL in S3] --> E[Python ETL]
    E --> P[PostgreSQL star schema]
    E --> C[ClickHouse star schema]
    P --> W[warehouse.orders: order grain]
    P --> S[marts.sales: day and restaurant]
    P --> D[marts.delivery: restaurant]
    C --> O[Native OLAP SQL]
    P --> O
    P -->|Explicit joins, read-only| Q[Superset: SQL Lab]
    W -->|Equivalent view queries| Q
    W -->|Read-only SQL| A[Superset: Multidimensional Analysis]
    S -->|Read-only SQL| B[Superset: Business Reporting]
    D -->|Read-only SQL| B
    M[(Separate Superset metadata DB)] --- A
    M --- B
```

The metadata database stores dashboard/chart configuration, saved queries and users, not a copy of the FTGO facts. The `bi_reader` PostgreSQL account can select from the three views and the four physical star-schema tables, with no write privileges on those relations. This is a deliberate classroom read-only grant for direct SQL Lab exercises; production BI roles may be restricted to approved views. The ETL quality table is not granted to this account.

### 9.1 Launch the prepared dashboards

From this lab directory, use the complete one-command demonstration for the default 20,000-order snapshot:

```bash
make demo
```

If the warehouse is already populated, use `make up` (or its existing alias `make superset-up`) to start all services and initialize BI without regenerating or loading data. Then run `make superset-smoke` to verify the existing nonempty snapshot. On an empty warehouse, `make up` makes the dashboards available but they have no order data yet.

For a staged SQL-first lesson, use `make up-core`, `make olap-prepare`, `make olap-compare`, `make superset-up`, and `make superset-smoke`. `olap-prepare` and `demo` replace the current lake object and both warehouse snapshots; ordinary startup does not.

Sign in with **admin / admin** (local classroom account only):

| Dashboard | Link | Registered datasets |
|---|---|---|
| FTGO Multidimensional Analysis | [Open](http://localhost:8089/superset/dashboard/ftgo-analytics/) | `warehouse.orders` |
| FTGO Business Reporting | [Open](http://localhost:8089/superset/dashboard/ftgo-business-reporting/) | `marts.sales`, `marts.delivery` |

The existing `apache/superset:6.0.0-dev` image, separate PostgreSQL metadata service and `bi` Compose profile are retained. Initialization upgrades the metadata database, creates the administrator if absent, imports a dashboard bundle generated from [build_dashboard.py](superset/build_dashboard.py), registers six saved queries, and starts the web server. The initialization script creates the ZIP in a writable temporary directory inside the container and removes it on exit. The `/lab-bi` source mount remains read-only. No prebuilt ZIP or host Python is required. To check the bundle offline with Python, run `python3 superset/test_bundle.py` from this lab directory. Stable UUIDs preserve the original dashboard URL and four existing charts; reimport updates the provided dashboard definition, so export any custom classroom edits before re-running initialization. No Superset example datasets are loaded.

### 9.2 FTGO Multidimensional Analysis — warehouse exploration

`warehouse.orders` exposes a denormalized view of the existing star schema, with one row per accepted order. Date (`day`, `year`, `month`, `day_of_month`), cuisine, restaurant and customer segment remain available for dynamic aggregation. There is no default time restriction on the synthetic January–March 2026 dates.

| Chart | Definition / expected default snapshot |
|---|---|
| Total orders | `COUNT(*)` = 20,000 |
| Total revenue (cents) | `SUM(amount_cents)` = 25,999,700 |
| Revenue by cuisine | Donut chart; Italian 8,793,100; Japanese 8,595,700; Mediterranean 8,610,900 cents |
| Daily sales by restaurant | Table grouped by day and restaurant, with order count, revenue and mean delivery duration; 1,080 groups |
| Revenue pivot | Cuisine and restaurant on rows, segment on columns; additive revenue measure, subtotals and totals |

![FTGO Multidimensional Analysis schematic](docs/ftgo-dashboard-preview.svg)

*Figure: reference values and simplified layout computed from the default OLAP generator, not a screenshot of a running Superset instance. The actual cuisine chart is a donut; the pivot also displays restaurant-level rows. The live charts query the loaded warehouse.*

Try these steps in class:

1. **Slice:** select `premium` in the Segment dashboard filter and apply it.
2. **Dice:** additionally select a cuisine and a subset of days, then apply the filters. All five warehouse charts use the detailed dataset.
3. **Roll-up / drill-down:** inspect cuisine subtotals and restaurant rows in the pivot. In Explore, change the grouping from cuisine to cuisine and restaurant, or add day for a finer breakdown.
4. **Calendar hierarchy:** in Explore, group by `year`, then `year` and `month`, and then `year`, `month` and `day_of_month` (or `day`). Month alone would mix years in a multi-year dataset. Save a separate chart if you want to keep the supplied dashboard unchanged.
5. **Pivot:** in Explore, exchange the row and column dimensions of the pivot chart. Use the same additive revenue metric.
6. Clear the filters. Observe that the grand total is again 25,999,700 cents for the default snapshot.

This pivot is a visual aggregation, not a materialized multidimensional cube and not a replacement for the eight SQL `CUBE` grouping sets. The latter are demonstrated in SQL Lab below.

### 9.3 FTGO Business Reporting — data mart reporting

The predefined mart grain determines which questions can be answered without returning to the warehouse detail.

| Dataset | Grain | Charts and metrics |
|---|---|---|
| `marts.sales` | Day × restaurant | Order KPI `SUM(orders)`, revenue KPI `SUM(revenue_cents)`, daily restaurant sales table |
| `marts.delivery` | Restaurant, full snapshot | Delivery KPI `SUM(deliveries)`, restaurant table with stored `avg_minutes` and `deliveries` |

![FTGO Business Reporting schematic](docs/ftgo-business-reporting-preview.svg)

*Figure: schematic computed from the same 20,000 orders, not a screenshot. Both previews can be regenerated with `python -m docs.build_dashboard_preview` from this lab directory.*

- Sales already contains order counts: `COUNT(*)` would count day/restaurant groups, not orders. Sum the stored counts and revenue instead.
- Delivery already contains a mean per restaurant: show it at that grain, rather than computing an unweighted mean of means. A global delivery mean should be computed from the detailed orders (or from exact sums and counts if available).
- The Day dashboard filter applies **only to Sales**. The Delivery view has no day column, so its two charts are excluded from that filter and always describe the full snapshot. This is intentional and makes the grain limitation visible.
- Customer segment and cuisine are not exposed by the marts; use Multidimensional Analysis when those dimensions are needed.

With all filters cleared, the Sales order and revenue totals reconcile with the warehouse KPIs. In this synthetic dataset each accepted order represents a delivery, so total deliveries also equals 20,000.

### 9.4 Direct star schema vs. ordinary view — same model, two access paths

**The star schema is the persisted dimensional model.** SQL OLAP does not require flattening it into a physical table. Superset Explore builds chart queries against a registered dataset (table, database view or virtual SQL dataset). The ordinary view is a convenient reusable query interface: it exposes all the dimensions together so each chart can select grouping columns without restating the joins. SQL Lab can also query the star schema directly.

```mermaid
flowchart LR
    F[warehouse.fact_orders] --- D[warehouse.dim_date]
    F --- R[warehouse.dim_restaurant]
    F --- C[warehouse.dim_customer]
    F --> J[Explicit JOIN and GROUP BY]
    D --> J
    R --> J
    C --> J
    F --> V[warehouse.orders: ordinary view]
    D --> V
    R --> V
    C --> V
    V --> A[GROUP BY on the view]
    J --> E[Same analytical result]
    A --> E
    V --> B[Superset Explore: charts and pivot]
```

The definition in [`sql/views.sql`](sql/views.sql) uses inner joins on the three dimension keys and contains **no GROUP BY**. With the validated FTGO snapshot, each fact matches exactly one row in each dimension. The view therefore has one row per order (20,000 by default), not one row per aggregate group.

| View columns | Source |
|---|---|
| `order_id`, `restaurant_id`, `customer_id`, `day`, `amount_cents`, `delivery_minutes` | `fact_orders` |
| `restaurant_name`, `cuisine` | `dim_restaurant` |
| `segment` | `dim_customer` |
| `year`, `month`, `day_of_month` | `dim_date` |

The three calendar columns are appended to preserve the original view column order. In contrast, `marts.sales` groups by day and restaurant; `marts.delivery` groups by restaurant. All three are ordinary, non-materialized views. None duplicates the fact data physically. The SQL engine expands a view definition into the query, and the optimizer plans the resulting scans, joins and aggregations. The plan is not required to be textually identical to the explicit-join plan. The order view is **not a data mart, nor a precomputed OLAP cube**.

#### A. Native SQL: explicit joins

[`sql/star_access/direct.sql`](sql/star_access/direct.sql):

```sql
SELECT d.year AS year, d.month AS month, r.cuisine AS cuisine,
       c.segment AS segment, COUNT(*) AS orders,
       SUM(f.amount_cents) AS revenue_cents
FROM warehouse.fact_orders f
JOIN warehouse.dim_date d ON f.day = d.day
JOIN warehouse.dim_restaurant r ON f.restaurant_id = r.restaurant_id
JOIN warehouse.dim_customer c ON f.customer_id = c.customer_id
GROUP BY d.year, d.month, r.cuisine, c.segment
ORDER BY year, month, cuisine, segment;
```

#### B. Equivalent SQL through the view

[`sql/star_access/view.sql`](sql/star_access/view.sql):

```sql
SELECT year, month, cuisine, segment, COUNT(*) AS orders,
       SUM(amount_cents) AS revenue_cents
FROM warehouse.orders
GROUP BY year, month, cuisine, segment
ORDER BY year, month, cuisine, segment;
```

Both queries use the same dimensions, measures and grouping grain: year × month × cuisine × customer segment. The default 20,000-order snapshot has 18 nonempty groups (3 months × 3 cuisines × 2 segments); total orders = 20,000 and total revenue = 25,999,700 cents. These reference values come from the deterministic generator, not a benchmark.

#### C. Compare results and query plans on both engines

```bash
make star-access-compare
make star-access-explain
```

The first command compares every row, including counts and revenue, for the explicit joins and the view in PostgreSQL and ClickHouse. It checks reconciliation with the original fact table. The second runs `EXPLAIN` for both access paths on each engine. Inspect table scans, joins and grouping/aggregation; the view may disappear as a named relation in the plan because the optimizer sees the underlying query. PostgreSQL and ClickHouse use different operators and cost models, and may choose different plans. Plain `EXPLAIN` does not measure runtime; it is not a speedup benchmark. The existing `make benchmark` remains a separate experiment.

For an existing installation, `make up` now reapplies the shared view definitions in both engines before building the tools image. This updates the view without truncating the tables. `make refresh-views` applies only the view definitions when the databases are already running. No volume deletion is required. The default `make up` (or `make superset-up`) also grants the read-only access and imports the updated calendar fields. Export custom BI edits before reimporting.

#### D. Repeat in Superset SQL Lab

Open SQL Lab / Saved Queries as the classroom admin and select the **FTGO PostgreSQL** connection. Initialization registers the following six queries:

| Saved query | Source | Purpose |
|---|---|---|
| FTGO Star — direct joins | [direct.sql](sql/star_access/direct.sql) | Monthly analysis via all three dimension joins |
| FTGO Star — warehouse view | [view.sql](sql/star_access/view.sql) | Same result via the registered dataset |
| FTGO Star — direct CUBE | [cube.sql](sql/olap/cube.sql) | CUBE over physical fact and dimension tables |
| FTGO OLAP — CUBE | [cube.sql](superset/queries/cube.sql) | Same eight grouping sets via the view |
| FTGO Star — direct ROLLUP | [rollup.sql](sql/olap/rollup.sql) | ROLLUP over the physical star schema |
| FTGO OLAP — ROLLUP | [rollup.sql](superset/queries/rollup.sql) | Same roll-up via the view |

Execute each pair. The native and view queries are equivalent as result sets; row order can differ. The default cube has 1,092 result rows, so set the SQL Lab row limit to at least 2,000. `grouping_mask = 7` identifies the cube grand total; ROLLUP uses masks 0, 1 and 3. Do not sum across grouping masks: each complete grouping set already reconciles to the same grand total.

Then use Explore on `warehouse.orders` to reproduce the first analysis: select `year`, `month`, `cuisine`, and `segment` as dimensions, and the `orders` and `revenue_cents` metrics. Superset generates a query against the view and PostgreSQL evaluates it. The two existing dashboards remain based on their original three registered datasets; the physical tables are accessible in SQL Lab but are not added as four redundant chart datasets.

### 9.5 Verification and cleanup

`make superset-smoke` checks both dashboard definitions, all three datasets, ten charts, five filter configurations, six saved queries, read-only access to the views and dimensional tables, direct/view result equivalence for all three query pairs, calendar column consistency, successful PostgreSQL EXPLAIN, mart reconciliation and PostgreSQL grouping-set totals. It does not replace checking chart rendering and filter interactions in a browser. After `make rebuild`, refresh the charts to see the new data. The lab uses synchronous queries; there is no Redis/Celery dependency.

```bash
make superset-logs
make superset-down  # stop only BI; preserve metadata and warehouse volumes
make down           # stop the whole lab, including BI services
```

The BI profile is enabled by the default Make startup and requires additional memory and image download space. Use `make up-core` to start the SQL-only stack on a constrained host. Use only localhost and disposable classroom credentials. `make reset` deletes all this lab's volumes, including dashboard metadata. This is not a production deployment.

### OLAP and BI references

- [PostgreSQL 16: GROUPING SETS, CUBE and ROLLUP](https://www.postgresql.org/docs/16/queries-table-expressions.html#QUERIES-GROUPING-SETS)
- [ClickHouse: GROUP BY, ROLLUP, CUBE](https://clickhouse.com/docs/sql-reference/statements/select/group-by)
- [ClickHouse: GROUPING](https://clickhouse.com/docs/sql-reference/aggregate-functions/grouping_function)
- [PostgreSQL 16: CREATE VIEW](https://www.postgresql.org/docs/16/sql-createview.html)
- [PostgreSQL 16: View rewriting](https://www.postgresql.org/docs/16/rules-views.html)
- [Apache Superset 6.0: Docker builds](https://superset.apache.org/docs/6.0.0/installation/docker-builds/)
- [Apache Superset 6.0: Docker Compose](https://superset.apache.org/docs/6.0.0/installation/docker-compose/)

## References

- [SeaweedFS](https://github.com/seaweedfs/seaweedfs)
- [PostgreSQL documentation](https://www.postgresql.org/docs/16/)
- [ClickHouse documentation](https://clickhouse.com/docs)
- [ClickHouse Python integration](https://clickhouse.com/integrations/python)

All exposed ports bind to localhost. Credentials are for disposable classroom environments only.

See [chapter validation notes](../VALIDATION.md) for completed static/unit checks and integration checks still required on a Docker host.
