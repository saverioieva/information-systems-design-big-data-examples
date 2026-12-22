# Hive and Spark SQL — Shared Catalog

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run shell commands from this lab directory unless otherwise indicated.

## Quick Start

<a id="quick-learning-path"></a>

Complete the Hive and Spark SQL topics first. This optional lab starts both independent engines and their shared catalog; no previously running lab is required.

```bash
make up WORKERS=2
make seed COUNT=20000
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), navigate to `hive-spark-shared-catalog/notebooks/` and open [09-hive-spark-interoperability.ipynb](notebooks/09-hive-spark-interoperability.ipynb). Run cells individually and inspect the output before continuing. Use a fresh kernel for each Spark application; stop the previous session with `spark.stop()` and shut down its kernel. Do not run headless tests concurrently with the interactive demonstration.

## Learning objectives and architecture

```mermaid
flowchart LR
 J[JupyterLab] --> H[HiveServer2]
 J --> S[Spark SQL driver and executors]
 H --> M[Hive Metastore]
 S --> M
 M --> P[(PostgreSQL metadata)]
 H --> Y[YARN / MapReduce]
 Y --> D[(HDFS Parquet)]
 S --> D
```

HiveServer2 4.1 and Spark 4.1 execute independent plans. Spark uses Standalone, while Hive uses MapReduce on YARN. Both resolve table names through the same remote Metastore. This is not Hive-on-Spark. PostgreSQL persists catalog metadata, not table rows.

## Experiment 1 — Hive writes, Spark reads

Run the first cells of notebook 09. `prepare_hive(conn)` executes [01-tables.sql](../shared/hive/sql/01-tables.sql) and [03-shared-catalog.sql](../shared/hive/sql/03-shared-catalog.sql). Hive creates and populates `ftgo.hive_shared_orders`, a nontransactional external Parquet table.

The Spark session enables Hive support with matching Metastore 4.1.0 client libraries. The first catalog access may download jars from Maven. Inspect the configuration in [spark_session.py](../shared/scripts/spark_session.py).

```python
spark.sql("SHOW TABLES IN ftgo").show()
spark.table("ftgo.hive_shared_orders").show(5)
```

Spark reads the files directly from HDFS, not through HiveServer2. Inspect `DESCRIBE FORMATTED` on Hive and the Spark physical plan.

## Experiment 2 — Spark writes, Hive reads

Continue notebook 09. `spark_create(spark)` writes compatible Parquet to `hdfs://namenode:8020/curated/spark-shared-orders` and registers `ftgo.spark_shared_orders` as an external Hive-format table. See [the implementation](../shared/scripts/hive_spark_smoke.py) for the actual DDL.

```sql
SELECT COUNT(*) AS n,
       SUM(CASE WHEN status='DELIVERED' THEN amount_cents ELSE 0 END) AS revenue_cents
FROM ftgo.spark_shared_orders;
```

Both engines must return the manifest totals (20,000 rows and 94,534,435 cents with the default seed). No export or second metadata copy is needed.

## Experiment 3 — Observe independent execution

Compare [YARN](http://localhost:8088) and [JobHistory](http://localhost:19888) for Hive jobs with [Spark Master](http://localhost:8080) and [Spark Application UI](http://localhost:4040) for Spark jobs. Inspect the same table locations in [HDFS](http://localhost:9870). The Spark UI exists while the driver runs.

Discuss why Spark can query compatible tables without HiveServer2 or YARN if the Metastore, HDFS and Spark workers remain available. This is a conceptual extension, not an automated service-shutdown experiment in the notebook. Do not assume general Hive ACID interoperability or write concurrently to the same table. Dedicated demo paths may be overwritten.

## Command reference and automated testing

| Command | Purpose |
|---|---|
| `make up WORKERS=2` | Start both engines, catalog and HDFS |
| `make seed COUNT=20000` | Seed HDFS input |
| `make test` | Verify both interoperability directions and exact totals |
| `make notebook` | Execute notebook 09 headlessly |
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

- [Spark Hive table integration](https://spark.apache.org/docs/4.1.0/sql-data-sources-hive-tables.html)
