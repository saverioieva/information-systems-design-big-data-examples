# Apache Hive on Object Storage — S3A and SeaweedFS

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run shell commands from this lab directory unless otherwise indicated.

## Quick Start

<a id="quick-learning-path"></a>

This lab repeats the Hive SQL workflow on S3-compatible storage. It starts its own required services; no previous Hive lab is required.

```bash
make up
make seed COUNT=20000
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), navigate to `hive-object-storage/notebooks/` and open [12-hive-s3-fundamentals.ipynb](notebooks/12-hive-s3-fundamentals.ipynb). Run cells individually and inspect the output before continuing. Use a fresh kernel for each Spark application; stop the previous session with `spark.stop()` and shut down its kernel. Do not run headless tests concurrently with the interactive demonstration.

## Learning objectives and architecture

Distinguish metadata, execution and storage; register external CSV objects; materialize partitioned columnar files; verify equivalent results on HDFS and S3.

```mermaid
flowchart LR
 J[JupyterLab / PyHive] --> HS[HiveServer2]
 HS --> M[Hive Metastore]
 M --> P[(PostgreSQL)]
 HS --> Y[YARN / MapReduce]
 HS --> O[(SeaweedFS S3)]
 Y --> O
 Y --> H[(HDFS staging and comparison)]
```

Hive 4.1 uses MapReduce in this lab. Spark is not required. S3A and the AWS SDK are matched to each Hadoop runtime at build time. HDFS remains necessary for staging, scratch and the comparison; the default warehouse is still HDFS. PostgreSQL holds metadata, not orders.

| Table | Location | Format | Partition |
|---|---|---|---|
| `ftgo.orders_csv` | `hdfs://namenode:8020/data/ftgo/orders` | CSV | None |
| `ftgo_s3.orders_csv` | `s3a://raw/orders/` | CSV | None |
| `ftgo_s3.orders_orc` | `s3a://curated/hive-object-storage/orc/` | ORC | order_date |
| `ftgo_s3.orders_parquet` | `s3a://curated/hive-object-storage/parquet/` | Parquet | order_date |

## Experiment 1 — Register and materialize S3 tables

Run notebook 12. Its `setup(conn)` helper executes the SQL in [03-s3.sql](../shared/hive/sql/03-s3.sql) and dynamic inserts implemented in [hive_s3.py](../shared/scripts/hive_s3.py). Read these sources to see the actual HiveQL; the helper is not a native Hive API.

```sql
DESCRIBE FORMATTED ftgo_s3.orders_csv;
SHOW PARTITIONS ftgo_s3.orders_orc;
SELECT COUNT(*) FROM ftgo_s3.orders_parquet;
```

The CSV registration does not copy data. The inserts create new ORC and Parquet objects. All three S3 tables are external: external ownership does not prevent Hive from writing data. Notebook 12 lists real keys and sizes using boto3. Observe date prefixes such as `order_date=2026-01-03/`; these are object key prefixes rather than HDFS directories.

## Experiment 2 — Compare HDFS and S3

Open [13-hive-hdfs-vs-s3.ipynb](notebooks/13-hive-hdfs-vs-s3.ipynb) after notebook 12. Both inputs were seeded with the same count and seed. Compare exact row counts, delivered revenue and per-date counts against the manifest. With the default seed expect 20,000 rows and 94,534,435 cents delivered revenue.

```sql
EXPLAIN EXTENDED SELECT SUM(amount_cents) FROM ftgo_s3.orders_orc
WHERE order_date='2026-01-03';
```

Compare with the unfiltered plan. Partition pruning selects prefixes; column projection selects columns within files. S3 does not provide HDFS block locality; rename generally involves copy/delete. Do not infer a fixed performance advantage from this small experiment.

## Monitoring

Use [YARN](http://localhost:8088) for active jobs, [MapReduce JobHistory](http://localhost:19888) for completed jobs, [HDFS](http://localhost:9870) for comparison input and [HiveServer2](http://localhost:10002) for SQL service status. The S3 API at `http://localhost:8333` is not a file browser; inspect keys with the notebook.

Setup and test rebuild the two dedicated curated prefixes and partition metadata. Do not run concurrent setup jobs. Reseed both inputs together after changing COUNT. Classroom credentials and the write protocol are not production recommendations.

## Command reference and automated testing

| Command | Purpose |
|---|---|
| `make up` | Start Hive, Hadoop/YARN, S3 and JupyterLab |
| `make seed COUNT=20000` | Seed identical HDFS and S3 inputs |
| `make setup` | Build tables without verification |
| `make test` | Rebuild and verify totals, partitions and S3 objects |
| `make notebook` | Execute notebooks 12 and 13 headlessly |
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

- [Hadoop S3A](https://hadoop.apache.org/docs/current/hadoop-aws/tools/hadoop-aws/index.html)
