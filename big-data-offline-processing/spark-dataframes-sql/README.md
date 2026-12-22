# Spark DataFrames and SQL

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run shell commands from this lab directory unless otherwise indicated.

## Quick Start

<a id="quick-learning-path"></a>

Start with HDFS for the first three notebooks. Object storage is added only for the final comparison.

```bash
make up WORKERS=2
make seed COUNT=20000
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), navigate to `spark-dataframes-sql/notebooks/` and open [05-spark-dataframes.ipynb](notebooks/05-spark-dataframes.ipynb). Run cells individually and inspect the output before continuing. Use a fresh kernel for each Spark application; stop the previous session with `spark.stop()` and shut down its kernel. Do not run headless tests concurrently with the interactive demonstration.

## Learning objectives and architecture

Use explicit schemas and relational expressions, compare SQL with the DataFrame API, inspect physical plans, and distinguish execution partitions from storage partitions.

```mermaid
flowchart LR
 J[JupyterLab driver] --> M[Spark Master]
 M --> W[Spark workers / executors]
 J <-->|Tasks and results| W
 W --> H[(HDFS)]
 W --> S[(SeaweedFS S3)]
```

Spark Standalone manages compute; YARN and HiveServer2 are not required. The notebooks show the native SparkSession builder, HDFS/S3A settings, executor resources and explicit CSV schemas. The session helper remains available for automated tests. Keep [Spark Master](http://localhost:8080), [Spark Application UI](http://localhost:4040) and [HDFS](http://localhost:9870) open.

## Experiment 1 — Schemas and physical formats (notebook 05)

Read the FTGO CSV files using an explicit schema. Inspect `printSchema()` and `show(5)`, then compare count and delivered revenue with the manifest. Expect 20,000 rows and 94,534,435 cents delivered revenue with the default seed.

```python
from pyspark.sql import functions as F
valid = df.filter((F.col("status") == "DELIVERED") & (F.col("amount_cents") > 0))
valid.agg(F.sum("amount_cents")).show()
```

The notebook writes partitioned Parquet to `/curated/ch8-orders` and JSON to `/curated/ch8-json` in HDFS, reloads both and checks row counts. Inspect date directories and file sizes in the NameNode UI. The malformed CSV exercise uses a distributed collection of lines and demonstrates `PERMISSIVE` parsing; try `FAILFAST` separately. A file format is not a table format.

## Experiment 2 — SQL and DataFrame equivalence (notebook 06)

Open [06-spark-sql.ipynb](notebooks/06-spark-sql.ipynb) with a fresh kernel. It reads raw CSV independently of notebook 05. Register temporary views and execute the same city-level delivered revenue query as Hive.

```sql
SELECT r.city, COUNT(*) AS orders, SUM(o.amount_cents) AS revenue_cents
FROM orders o JOIN restaurants r ON o.restaurant_id=r.restaurant_id
WHERE o.status='DELIVERED' GROUP BY r.city;
```

The notebook checks equality in both directions with `exceptAll` and verifies the manifest revenue. Temporary views are session-scoped, not persistent Metastore tables. Both APIs use the same SQL optimizer. Convert only bounded summaries to Pandas for plotting.

## Experiment 3 — Physical plans and optimization (notebook 07)

Open [07-spark-optimization.ipynb](notebooks/07-spark-optimization.ipynb). It creates its own partitioned Parquet output at `/curated/ch8-opt`.

| Plan field | What to observe |
|---|---|
| `PartitionFilters` | Date directories selected before scanning |
| `PushedFilters` | Predicates passed to the reader; residual filtering may remain |
| `ReadSchema` | Columns requested from the file reader |
| `Exchange` / `BroadcastExchange` | Data redistribution or broadcast of a small input |

Compare the CSV and Parquet aggregates and verify equal results. Inspect scan and shuffle metrics in Spark UI. A count can prune selected columns, so inspect the plan for the actual aggregate as well. The notebook disables automatic broadcast for one comparison and explicitly broadcasts the lookup for the other. Timing is illustrative, not a controlled benchmark.

## Experiment 4 — HDFS versus Object Storage (notebook 08)

Stop the previous Spark session and kernel. Keep HDFS running and add S3:

```bash
make up-s3 WORKERS=2
make seed-s3 COUNT=20000
```

Open [08-spark-hdfs-s3.ipynb](notebooks/08-spark-hdfs-s3.ipynb). The same schema and aggregation read `hdfs://namenode:8020/data/ftgo/orders/` and `s3a://raw/orders/`. Compare all per-restaurant delivered revenue totals, then write partitioned Parquet to `s3a://curated/ch8-orders/` and verify the row count. Both stores must be available for this notebook. For S3-only smoke testing, stop the shared stack first and start `make up-s3` followed by `make seed-s3` and `make test-s3`.

The connector, endpoint and storage semantics differ, but the relational computation does not. Do not interpret the example as a production S3 commit benchmark.

## Command reference and automated testing

| Command | Purpose |
|---|---|
| `make up WORKERS=2` / `make seed` | Start and seed HDFS path |
| `make up-s3 WORKERS=2` / `make seed-s3` | Start and seed S3 path |
| `make test` / `make test-s3` | Validate the respective storage path and exact results |
| `make notebook` | Execute notebook 05 headlessly |
| `make -C ../shared run-notebook NOTEBOOK=06-spark-sql.ipynb` | Execute notebook 06; substitute the filename for 07 or 08 after preparing its services |
| `make doctor` | Inspect Docker resources, configuration and running services |
| `make status` / `make logs` | Inspect shared services and recent logs |
| `make down` | Stop the shared stack, preserving volumes |

## Troubleshooting and cleanup

- Stop other course stacks if host ports are occupied. Initial builds and dependency downloads require internet access.
- If a service fails, use `make doctor` and `make logs` before retrying startup. For HDFS/YARN workloads check live DataNodes and registered NodeManagers.
- If a notebook is missing, restart JupyterLab to populate missing workspace copies. Existing copies are intentionally preserved after Git updates; back up a working copy before replacing it with the original.
- Close database connections and stop Spark sessions where applicable. Shut down notebook kernels before `make down`.
- Output paths are lab-owned and may be overwritten on reruns. Never place unrelated data there. `make -C ../shared reset` deletes shared volumes, including notebook work; it is not a troubleshooting command.

See the [shared infrastructure guide](../shared/README.md) for diagnostics and workspace management.

## References

- [Spark SQL guide](https://spark.apache.org/docs/4.1.0/sql-programming-guide.html)
- [Spark SQL performance tuning](https://spark.apache.org/docs/4.1.0/sql-performance-tuning.html)
