# Optional — Modern Data Lakehouse with Iceberg

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run shell commands from this lab directory unless otherwise indicated.

## Quick Start

<a id="quick-learning-path"></a>

This lab uses Spark 4.1.0 and Iceberg 1.12.0 with a JDBC catalog. The notebook inserts two small example rows itself; seeding FTGO is optional for this demonstration.

```bash
make up WORKERS=2
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), navigate to `spark-iceberg-lakehouse/notebooks/` and open [10-iceberg-lakehouse.ipynb](notebooks/10-iceberg-lakehouse.ipynb). Run cells individually and inspect the output before continuing. Use a fresh kernel for each Spark application; stop the previous session with `spark.stop()` and shut down its kernel. Do not run headless tests concurrently with the interactive demonstration.

## Learning objectives and architecture

Distinguish Parquet files from Iceberg tables, inspect snapshots, evolve a schema and query an earlier table state.

```mermaid
flowchart LR
 J[JupyterLab / Spark] --> C[Iceberg JDBC Catalog]
 C --> P[(PostgreSQL table pointers)]
 J --> W[Spark executors]
 W --> S[(SeaweedFS: metadata and Parquet)]
 J --> S
```

The catalog resolves table metadata and coordinates pointer commits. Iceberg metadata and manifests track data files and snapshots in S3; Parquet stores the rows. HadoopFileIO uses S3A. This is not a REST catalog, and neither HiveServer2 nor YARN is required.

## Experiment 1 — Configure and create a table

Use a fresh kernel: Iceberg extensions and catalog configuration must be set before SparkSession starts. The notebook calls `session(..., iceberg=True)`; inspect [spark_session.py](../shared/scripts/spark_session.py) to see the native builder configuration, JDBC catalog and warehouse `s3a://curated/iceberg`.

```sql
CREATE NAMESPACE IF NOT EXISTS lake.ftgo;
CREATE TABLE lake.ftgo.orders_demo (id INT, amount_cents BIGINT) USING iceberg;
INSERT INTO lake.ftgo.orders_demo VALUES (1,1200),(2,2500);
```

The notebook drops only its own demo table with PURGE before recreating it. Record the snapshot ID after the insert. Initial total: 3,700 cents.

## Experiment 2 — Schema evolution and time travel

```sql
ALTER TABLE lake.ftgo.orders_demo ADD COLUMN status STRING;
UPDATE lake.ftgo.orders_demo SET amount_cents=3000,status='DELIVERED' WHERE id=2;
```

Query the current state and the recorded snapshot using `VERSION AS OF` with the actual snapshot ID. The notebook asserts current total 4,200 cents and historical total 3,700 cents. Adding a column changes table metadata; updating rows creates a new committed table state. Do not assume every schema change creates a data snapshot.

## Experiment 3 — Inspect table metadata

```sql
SELECT snapshot_id, operation, committed_at FROM lake.ftgo.orders_demo.snapshots;
```

Inspect metadata and Parquet keys under `curated/iceberg/` using boto3 from Jupyter. Compare with plain partitioned Parquet from the DataFrame lab. Append another row as an exercise and query the retained snapshots. No snapshot expiry is performed; do not delete data files manually.

Use [Spark Master](http://localhost:8080) and [Spark Application UI](http://localhost:4040) to inspect execution. PostgreSQL is the catalog backend, not the analytical data store.

## Command reference and automated testing

| Command | Purpose |
|---|---|
| `make up WORKERS=2` | Start Spark, S3, JDBC catalog database and JupyterLab |
| `make seed` | Optional FTGO input for extensions |
| `make test` | Verify current and previous totals using separate `lake.ftgo.smoke` table |
| `make notebook` | Execute notebook 10 headlessly |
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

- [Iceberg Spark configuration](https://iceberg.apache.org/docs/1.12.0/spark-configuration/)
- [Iceberg JDBC catalog](https://iceberg.apache.org/docs/1.12.0/jdbc/)
