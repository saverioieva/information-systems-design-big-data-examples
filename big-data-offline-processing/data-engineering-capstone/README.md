# Optional — FTGO Data Engineering Capstone

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run shell commands from this lab directory unless otherwise indicated.

## Quick Start

<a id="quick-learning-path"></a>

Conclude the chapter by preparing a reusable analytical dataset on S3. This is data engineering, not model training.

```bash
make up WORKERS=2
make seed COUNT=20000
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), navigate to `data-engineering-capstone/notebooks/` and open [11-data-engineering-capstone.ipynb](notebooks/11-data-engineering-capstone.ipynb). Run cells individually and inspect the output before continuing. Use a fresh kernel for each Spark application; stop the previous session with `spark.stop()` and shut down its kernel. Do not run headless tests concurrently with the interactive demonstration.

## Learning objectives and architecture

Apply quality checks, deduplicate orders, aggregate features, persist partitioned Parquet and collect only a bounded summary to the driver.

```mermaid
flowchart LR
 R[(S3 raw CSV)] --> V[Spark validation and deduplication]
 V --> A[Restaurant/day aggregation]
 A --> P[(S3 partitioned Parquet)]
 P --> N[JupyterLab bounded analysis]
```

Spark Standalone executes the pipeline; no Hive, HDFS, YARN or additional ML framework is needed. The input is `s3a://raw/orders/`.

## Experiment 1 — Data quality

Inspect the source schema and row count. The notebook checks non-null order IDs and positive amounts, then removes duplicate order IDs. The default synthetic source is clean; compare raw and valid counts rather than assuming records will be rejected. As an exercise inject invalid and duplicate records in a separate DataFrame, not in the shared raw objects. These checks are intentionally limited; conflicting duplicates need a deterministic business rule in production.

## Experiment 2 — Aggregate delivered orders

```python
from pyspark.sql import functions as F
features = valid.filter(F.col("status") == "DELIVERED").groupBy(
    "restaurant_id", "order_date"
).agg(F.count("*").alias("n_orders"),
      F.sum("amount_cents").alias("revenue_cents"),
      F.avg("delivery_minutes").alias("mean_delivery_minutes"))
```

Each output row represents a restaurant/day with delivered orders. Monetary values remain integer cents. Compare the sum of `n_orders` and `revenue_cents` with the manifest as an additional exercise: with the clean default seed expect 17,966 delivered orders and 94,534,435 cents. The notebook itself prints counts but does not assert these totals.

## Experiment 3 — Materialize and reuse features

The notebook writes `s3a://curated/features/` in overwrite mode, partitioned by `order_date`, and reloads the Parquet dataset. Inspect keys with boto3 and observe the date prefixes. The output is a collection of Parquet files, not an Iceberg table. Only a bounded daily summary (up to 30 rows) is converted to Pandas for plotting; distributed aggregation happens in Spark.

## Experiment 4 — Bridge to Data Science

Discuss a next-day prediction task: which features are available at prediction time? Same-day delivered revenue and delivery duration may leak future information. Define the prediction timestamp, construct lagged features and split chronologically before training. This notebook deliberately stops before model fitting or evaluation.

Use [Spark Master](http://localhost:8080) and [Spark Application UI](http://localhost:4040) to inspect jobs and stages. `make test` checks the underlying Spark/S3 path; it is not an end-to-end feature-pipeline test. Execute notebook 11 for the full pipeline.

## Command reference and automated testing

| Command | Purpose |
|---|---|
| `make up WORKERS=2` | Start Spark, S3 and JupyterLab |
| `make seed COUNT=20000` | Generate and upload FTGO input |
| `make test` | Check Spark/S3 integration |
| `make notebook` | Execute the complete feature notebook headlessly |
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

- [Spark SQL and DataFrames](https://spark.apache.org/docs/4.1.0/sql-programming-guide.html)
