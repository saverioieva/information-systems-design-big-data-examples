# Apache Hive on HDFS — Distributed SQL

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run shell commands from this lab directory unless otherwise indicated.

## Quick Start

<a id="quick-learning-path"></a>

```bash
make up
make seed COUNT=20000
make setup
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), navigate to `hive-hdfs-warehouse/notebooks/` and run [01-hive-fundamentals.ipynb](notebooks/01-hive-fundamentals.ipynb), followed by [02-hive-storage-formats.ipynb](notebooks/02-hive-storage-formats.ipynb). The second notebook creates the format tables itself; there is no need to run `make formats` beforehand. Run cells individually. Keep the HDFS, YARN and JobHistory interfaces listed below open. Close the first notebook connection before starting the second. Alternatively, use Beeline and the SQL examples below. Run `make test` separately to verify the source data.

## Learning objectives

- Separate SQL clients, query execution, metadata management and distributed storage.
- Register existing HDFS files as external tables without copying their contents.
- Execute joins and aggregations using HiveQL and inspect distributed execution on YARN.
- Compare external and managed tables, CSV, ORC and Parquet, partitioning and bucketing.
- Observe partition pruning and validate analytical results against the source dataset.

## 1. Architecture

```mermaid
flowchart TD
  C[JupyterLab / PyHive or Beeline] <-->|HiveQL and results| HS[HiveServer2: driver, compiler, optimizer]
  HS <-->|Table metadata| M[Remote Hive Metastore]
  M <-->|Metadata persistence| P[(PostgreSQL)]
  HS -->|Submit distributed jobs| RM[YARN ResourceManager]
  RM -->|Allocate resources| W[MapReduce application and tasks on worker nodes]
  W <-->|Read and write table data| H[(HDFS)]
  HS <-->|Filesystem operations| H
```

Hive provides a SQL interface over distributed data. HiveServer2 accepts client sessions, compiles queries and coordinates execution. The Metastore stores table definitions, column types, partition metadata and locations in PostgreSQL; it does not store the order records or execute analytical queries. HDFS holds the actual files. YARN allocates resources to MapReduce applications; tasks execute on worker nodes rather than in the ResourceManager.

The lab uses Hive 4.1.0 and Hadoop 3.5.0 with `hive.execution.engine=mr`. MapReduce is retained to demonstrate the historical SQL-to-distributed-job execution path, not as a recommendation for new production Hive deployments. Hive 4.1 defaults to Tez; that engine is outside this experiment. Spark is not required as an execution engine here.

## 2. Infrastructure and interfaces

| Component | Role | Access |
|---|---|---|
| HiveServer2 | SQL sessions and execution | [Web UI](http://localhost:10002), JDBC/Thrift port 10000 |
| Hive Metastore | Remote catalog | `metastore:9083` (internal) |
| PostgreSQL 16.6 | Catalog persistence | `postgres:5432/metastore_db` (internal) |
| NameNode | HDFS namespace and block metadata | [HDFS UI](http://localhost:9870) |
| Three DataNodes | HDFS blocks; co-located NodeManagers | Internal Docker network |
| ResourceManager | YARN resource allocation | [YARN UI](http://localhost:8088) |
| JobHistory Server | Completed MapReduce jobs | [JobHistory UI](http://localhost:19888) |
| JupyterLab | Python client, dataset generator and notebooks | [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) |

Docker Compose and Make are required; the first build needs internet access. Stop other course stacks using the same host ports before starting. The lab uses local-only published ports, NOSASL authentication and simplified permissions for teaching, not production security.

`make up` starts HDFS, YARN, JobHistory, JupyterLab, PostgreSQL, Metastore and HiveServer2. JupyterLab hosts the generator and PyHive client even when you choose to use Beeline instead of opening notebooks.

## 3. Dataset and source layout

`make seed COUNT=20000` generates four headered CSV order files, a restaurant lookup file and a JSON manifest, then uploads them to HDFS. The generator uses seed 42 by default. Monetary values are integer cents.

| Orders field | Hive type | Meaning |
|---|---|---|
| order_id | BIGINT | Order identifier |
| restaurant_id | INT | Restaurant lookup key |
| customer_id | INT | Customer identifier |
| order_date | STRING | ISO date |
| amount_cents | BIGINT | Order amount |
| status | STRING | DELIVERED or CANCELLED |
| delivery_minutes | INT | Delivery duration; zero for cancelled orders |

The restaurant lookup has `restaurant_id INT`, `restaurant_name STRING`, and `city STRING`. The logical relationship is many orders to one restaurant; Hive does not enforce a foreign key in these definitions.

```mermaid
erDiagram
  RESTAURANTS ||--o{ ORDERS_CSV : restaurant_id
  RESTAURANTS {
    int restaurant_id
    string restaurant_name
    string city
  }
  ORDERS_CSV {
    bigint order_id
    int restaurant_id
    int customer_id
    string order_date
    bigint amount_cents
    string status
    int delivery_minutes
  }
```

Default generator reference values: 20,000 orders, 50 restaurants, customer IDs drawn from 1–1,000, 30 dates in January 2026, 17,966 delivered orders and 94,534,435 cents of delivered revenue. The manifest is the reference when COUNT changes. These values are generated locally, not measured Hive outputs.

Inspect source files:

```bash
(cd ../shared && docker compose --profile hadoop exec namenode hdfs dfs -ls -R /data/ftgo)
```

## 4. External tables and schema-on-read

`make setup` executes [01-tables.sql](../shared/hive/sql/01-tables.sql). The existing CSV files remain in their original HDFS directories. The table definition tells Hive how to interpret them at query time.

```sql
CREATE EXTERNAL TABLE IF NOT EXISTS ftgo.orders_csv (
 order_id BIGINT, restaurant_id INT, customer_id INT, order_date STRING,
 amount_cents BIGINT, status STRING, delivery_minutes INT
) ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
LOCATION 'hdfs://namenode:8020/data/ftgo/orders'
TBLPROPERTIES ('skip.header.line.count'='1');
```

This is the actual orders definition (the script first creates database `ftgo`). The restaurant table points to `/data/ftgo/restaurants`. Registering the schema does not convert or validate every existing CSV row.

To run SQL directly, open Beeline:

```bash
(cd ../shared && docker compose --profile hadoop --profile hive exec hiveserver2 beeline -u 'jdbc:hive2://hiveserver2:10000/default;auth=noSasl' -n hive)
```

```sql
SHOW TABLES IN ftgo;
DESCRIBE FORMATTED ftgo.orders_csv;
SELECT * FROM ftgo.orders_csv LIMIT 5;
SELECT COUNT(*) FROM ftgo.orders_csv;
```

Observe the external table type, location, input format and columns. Expect 20,000 rows with the default seed.

## 5. Distributed SQL and query execution

Notebook 01 uses the following join and aggregation:

```sql
SELECT r.city, COUNT(*) AS orders, SUM(o.amount_cents) AS revenue_cents
FROM ftgo.orders_csv o
JOIN ftgo.restaurants r ON o.restaurant_id=r.restaurant_id
WHERE o.status='DELIVERED'
GROUP BY r.city;
```

The result has one row per city with delivered orders. Its revenue sum must equal `delivered_revenue_cents` in the manifest. The notebook verifies this and plots the aggregated result with Pandas; it does not load the entire orders dataset into Pandas for computation.

Prefix the query with `EXPLAIN` to inspect the plan. Look for scans, filters, joins and aggregation operators. The optimizer chooses the physical strategy; a small lookup may allow a map-side join. Do not assume every SQL statement produces exactly one MapReduce job or that every join requires a shuffle.

```mermaid
flowchart LR
  S[HiveQL] --> C[Compile and optimize]
  C --> E[Execution plan]
  E --> J[MapReduce jobs on YARN]
  J --> R[Aggregated results]
  H[(HDFS files)] --> J
```

While the query runs, inspect the ResourceManager UI; after completion inspect JobHistory for map/reduce tasks, counters and elapsed times. Use `make -C ../shared yarn-status` for a CLI summary.

## 6. Managed tables and storage formats

Open [02-hive-storage-formats.ipynb](notebooks/02-hive-storage-formats.ipynb) after notebook 01. Inspect the raw HDFS directory before executing the writes, then compare the warehouse layout afterward.

Run notebook 02 or, for SQL-only preparation, `make formats`. Both execute [02-formats.sql](../shared/hive/sql/02-formats.sql), which drops and recreates only the three lab-owned managed tables. Do not run both unnecessarily.

```mermaid
flowchart TD
  C[External orders_csv: existing CSV files] -->|INSERT OVERWRITE| O[Managed orders_orc: partitioned by order_date]
  C -->|INSERT OVERWRITE| P[Managed orders_parquet: unpartitioned]
  C -->|INSERT OVERWRITE| B[Managed orders_bucketed: four restaurant_id buckets]
```

| Table | Format | Organization |
|---|---|---|
| orders_csv | CSV / TEXTFILE | External, four source files |
| orders_orc | ORC | Managed, partitioned by order_date |
| orders_parquet | Parquet | Managed, unpartitioned |
| orders_bucketed | ORC | Managed, four logical buckets on restaurant_id |

All three managed tables are explicitly nontransactional. Unlike external table registration, `INSERT OVERWRITE` reads source records and writes new files. Dropping a managed table normally removes its data as well as metadata; dropping the external table in this lab normally preserves the source files (no purge option is configured).

| Feature | CSV | ORC | Parquet |
|---|---|---|---|
| Representation | Delimited text | Binary columnar | Binary columnar |
| Embedded typed schema | No | Yes | Yes |
| Column projection at storage level | No | Yes | Yes |
| Compression and encoding | Not intrinsic | Native | Native |
| Statistics-based skipping | Not intrinsic | Supported | Supported |

Compare row counts in all four tables; each must match the source. Columnar formats can reduce I/O for analytical queries selecting a subset of columns, but performance depends on layout, compression, query and execution overhead.

## 7. Partitioning and partition pruning

The ORC table uses `PARTITIONED BY (order_date STRING)`. Dynamic partition insertion routes each record to its date partition. The date is supplied as the last selected column in the actual INSERT statement.

```mermaid
flowchart TD
  T[orders_orc] --> D1[order_date=2026-01-01]
  T --> D2[order_date=2026-01-02]
  T --> D3[order_date=2026-01-03]
  T --> DN[Other dates]
  Q[Filter order_date = 2026-01-03] --> D3
  style D3 fill:#dcefe1,stroke:#548960,color:#234735
```

```sql
SHOW PARTITIONS ftgo.orders_orc;
EXPLAIN SELECT SUM(amount_cents) FROM ftgo.orders_orc;
EXPLAIN SELECT SUM(amount_cents) FROM ftgo.orders_orc
WHERE order_date='2026-01-03';
SELECT SUM(amount_cents) FROM ftgo.orders_orc
WHERE order_date='2026-01-03';
SELECT SUM(amount_cents) FROM ftgo.orders_csv
WHERE order_date='2026-01-03';
```

Expect 30 date partitions with the default dataset. Compare partition information in the two plans; the date predicate permits pruning unrelated partitions. The two filtered sums must match (they include all statuses, unlike the delivered-revenue example). Partition pruning skips partitions; predicate pushdown can skip data within files using format statistics. These are distinct optimizations.

## 8. Bucketing

`orders_bucketed` uses `CLUSTERED BY (restaurant_id) INTO 4 BUCKETS STORED AS ORC`. Bucketing assigns records to logical buckets using a hash of the bucketing key according to Hive's bucketing rules.

```mermaid
flowchart TD
  R[Orders] --> H[Hash restaurant_id and assign bucket]
  H --> B0[Bucket 0]
  H --> B1[Bucket 1]
  H --> B2[Bucket 2]
  H --> B3[Bucket 3]
```

```sql
DESCRIBE FORMATTED ftgo.orders_bucketed;
SELECT COUNT(*) FROM ftgo.orders_bucketed;
```

Observe the bucketing column and bucket count. Unlike date partitions, buckets are not named by restaurant ID. Compatible bucketing may help certain joins or sampling, but does not guarantee a shuffle-free join. Four logical buckets do not imply exactly four physical files in every execution configuration.

## 9. Inspect physical storage

```bash
(cd ../shared && docker compose --profile hadoop exec namenode hdfs dfs -ls -R /warehouse/ftgo.db)
(cd ../shared && docker compose --profile hadoop exec namenode hdfs dfs -du -h /warehouse/ftgo.db)
(cd ../shared && docker compose --profile hadoop exec namenode hdfs dfs -du -h /data/ftgo/orders)
```

Confirm actual table locations with `DESCRIBE FORMATTED` first; use those paths if they differ. Compare logical file sizes and space consumed with replication, not just file counts. The ORC table is partitioned while Parquet is not, so this is a comparison of the implemented layouts, not an isolated codec benchmark. Small files and job startup overhead may dominate this dataset.

Optional exercise: drop only `ftgo.orders_csv`, inspect `/data/ftgo/orders` to confirm files remain, and run `make setup` to restore the metadata. Do not drop unrelated tables.

## 10. Hive and Spark: separate engines, shared catalog

HiveServer2 and Spark SQL can independently query compatible tables using a shared Hive Metastore and shared storage. This is different from the historical Hive-on-Spark internal execution engine, which is not available in Hive 4. The catalog is not a query engine. After studying Spark SQL, follow the separate [Hive and Spark Shared Catalog](../hive-spark-shared-catalog/) lab for bidirectional Parquet table access. No general Hive ACID interoperability is implied.

## 11. Commands, testing and cleanup

| Command | Purpose |
|---|---|
| `make up` | Start the Hive/Hadoop infrastructure and JupyterLab |
| `make seed COUNT=20000` | Generate and upload source data |
| `make setup` | Register external tables |
| `make test` | Check exact source count and delivered revenue through Hive |
| `make notebook` | Execute notebook 01 without a browser |
| `make formats` | Recreate the three managed format tables |
| `make -C ../shared run-notebook NOTEBOOK=02-hive-storage-formats.ipynb` | Execute notebook 02 without a browser |
| `make -C ../shared status` | Inspect services |
| `make -C ../shared logs` | Inspect recent service logs |
| `make down` | Stop Hive and Hadoop, retaining data |
| `make -C ../shared down` | Stop the whole shared stack, including JupyterLab |

`make -C ../shared reset` deletes shared Docker volumes, including HDFS data and catalog metadata. Use it only for an intentional destructive reset.

If YARN fails with `Queue configuration missing child queue names for root`, check that `../shared/conf/capacity-scheduler.xml` defines `yarn.scheduler.capacity.root.queues` and is visible in the ResourceManager at `/conf/capacity-scheduler.xml`. Do not reset HDFS to fix a scheduler configuration error.

## Source files and further reading

- [Shared Makefile](../shared/Makefile) and [Compose configuration](../shared/docker-compose.yml)
- [Dataset generator](../shared/scripts/generate.py), [PyHive client](../shared/scripts/hive_client.py), [Hive demo](../shared/scripts/hive_demo.py)
- [Hive configuration](../shared/hive/conf/) and [Metastore configuration](../shared/hive/metastore-conf/)
- [Apache Hive documentation](https://hive.apache.org/)
- [Apache Hadoop documentation](https://hadoop.apache.org/docs/current/)

For the corresponding Hive experiment on S3-compatible object
storage, including partitioned ORC and Parquet tables and a
comparison with HDFS, see [Hive Object Storage](../hive-object-storage/).

For the separate interoperability experiment after Spark SQL, see [Hive and Spark Shared Catalog](../hive-spark-shared-catalog/).

### Infrastructure diagnostics

Run `make doctor` to inspect Docker resources, Compose configuration, service status, and Hadoop hostname resolution (when running). `make logs` shows recent shared-stack logs. These commands do not start services or delete data. See the [shared infrastructure guide](../shared/README.md) for restart and smoke-test guidance.
