# Spark DataFrames and SQL

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run commands from this lab directory unless otherwise indicated.

## What this example demonstrates

Explicit schema, DataFrame transformations, CSV/JSON/Parquet, relational queries, logical and physical plans, projection and predicate pushdown, partition pruning, broadcast joins and storage portability. It uses the same FTGO dataset and analytical questions as Hive.

## Quick learning path

```bash
make up WORKERS=2
make seed COUNT=20000
make test
# for S3 comparison, leave HDFS up and add S3:
make up-s3
make seed-s3 COUNT=20000
make test-s3
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) and navigate to `spark-dataframes-sql/notebooks/`. Run [05-spark-dataframes](notebooks/05-spark-dataframes.ipynb), [06-spark-sql](notebooks/06-spark-sql.ipynb), [07-spark-optimization](notebooks/07-spark-optimization.ipynb), and [08-spark-hdfs-s3](notebooks/08-spark-hdfs-s3.ipynb). Stop each Spark session and shut down its kernel before starting the next. Only notebook 08 requires both storage services. For headless execution use `make -C ../shared run-notebook NOTEBOOK=06-spark-sql.ipynb` etc.

## Architecture

```mermaid
flowchart LR
 J[JupyterLab] --> D[PySpark driver]
 D --> W[Spark workers]
 W --> H[(HDFS)]
 W --> S[(S3 / SeaweedFS)]
 D --> P[Bounded Pandas / charts]
```

## Complete walkthrough

1. Read headered CSV with explicit schema. Compare row count, delivered revenue and data types. Write/reload partitioned Parquet and JSON. Examine permissive parsing of malformed values.
2. Run the same JOIN and GROUP BY as Hive, now using Spark SQL and DataFrame API; compare exact results and query plans. Temporary views are session-scoped, not Hive Metastore-managed tables.
3. Inspect `PartitionFilters`, `PushedFilters` and `ReadSchema` in `explain("formatted")`; compare CSV with partitioned Parquet, use HDFS `du` to inspect sizes and the Spark UI for scan/shuffle metrics. Force a broadcast join and compare the plan. No fixed speedup is promised.
4. Read the identical CSV dataset from HDFS and S3A. Verify the per-restaurant totals match and write Parquet to S3. Note that `s3a://` uses an S3-compatible endpoint, not a local filesystem.
5. Use Pandas only on a bounded aggregation (`limit(10).toPandas()`), and discuss the driver-memory boundary. Do not collect full large datasets.

## Testing and cleanup

`make test` validates HDFS input, Word Count, exact revenue and partitioned Parquet round-trip; `make test-s3` does the same for S3. `make down` keeps data. Notebook outputs use dedicated lab-owned paths and are overwritten on reruns.

### Infrastructure diagnostics

Run `make doctor` to inspect Docker resources, Compose configuration, service status, and Hadoop hostname resolution (when running). `make logs` shows recent shared-stack logs. These commands do not start services or delete data. See the [shared infrastructure guide](../shared/README.md) for restart and smoke-test guidance.
