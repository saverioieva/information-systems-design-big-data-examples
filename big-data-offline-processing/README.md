# Distributed Data Processing and Analytics

Chapter 8 of **Information Systems Design and Big Data** (A.Y. 2026/27). Hands-on HiveQL and PySpark on real distributed services, with JupyterLab as the unified notebook environment. The five guided labs use a shared Compose stack and the same deterministic FTGO dataset. Each lab has its own entry-point Makefile; start only the required services. Complete [Chapter 7](../fundamentals-big-data-platform/README.md) first.

## What this chapter demonstrates

| Lab | Learning objectives | Slide alignment |
|---|---|---|
| [Apache Hive on HDFS](hive-hdfs-warehouse/) | HiveQL, remote metastore, external/managed tables, partitions, buckets, file formats, shared Hive/Spark catalog | 2–11 |
| [Spark RDD and Distributed Execution](spark-rdd-fundamentals/) | RDDs, transformations/actions, jobs, stages, shuffle, cache, shared variables | 12–43 |
| [Spark DataFrames and SQL](spark-dataframes-sql/) | schemas, CSV/JSON/Parquet, Spark SQL, joins, plans, HDFS/S3 | 44–52 |
| [Modern Data Lakehouse](spark-iceberg-lakehouse/) | Iceberg table format, snapshots, schema evolution | 53 (optional) |
| [Data Engineering Capstone](data-engineering-capstone/) | raw data to feature-ready Parquet and bounded analysis | 54 (optional) |

## Quick learning path

Run commands from this directory. The subdirectories also provide delegated Makefiles and guided READMEs.

### 1. Hive

```bash
make hive-up
make seed-hdfs COUNT=20000
make hive-setup
make smoke-hive
# open JupyterLab, run notebooks 01 and 02
make hive-down
```

### 2. Spark with HDFS

```bash
make spark-hdfs-up WORKERS=2
make seed-hdfs COUNT=20000
make smoke-spark-hdfs
# open JupyterLab, run notebooks 03 to 07
```

### 3. Spark with S3

```bash
make spark-s3-up WORKERS=2
make seed-s3 COUNT=20000
make smoke-spark-s3
# run notebook 08 for HDFS/S3 comparison (both stores must be up)
# stop Hadoop if only using S3 next
make hadoop-down
make test
make down
```

### 4. Shared Hive catalog (after Spark SQL)

```bash
make hive-spark-up WORKERS=2
make seed-hdfs COUNT=20000
make smoke-hive-spark
# run notebook 11
make down
```

See [the Hive lab](hive-hdfs-warehouse/README.md#shared-catalog-hive-and-spark-sql) for the bidirectional experiment. This is shared metadata and storage, not Hive executing on Spark.

### 5. Optional extensions

Follow the [Iceberg lab](spark-iceberg-lakehouse/README.md) (notebook 09) and the [capstone](data-engineering-capstone/README.md) (notebook 10) from their own directories. Each guide specifies startup, seeding, tests and cleanup.

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), navigate to `notebooks/` and execute each selected notebook cell by cell. **Use one Spark kernel/application at a time**: run the cleanup cell with `spark.stop()` where provided, or stop the session explicitly; shut down the kernel before opening the next one, especially the Iceberg notebook. Headless execution: `make run-notebook NOTEBOOK=03-spark-rdd.ipynb` (requires the corresponding services and seeded dataset). Outputs are written to `/tmp` inside the notebook container, not committed to the repository.

## Requirements and services

Docker Engine/Desktop with Compose v2 and Make. No local Python, Java, AWS account or external data. For Hive/Hadoop, allow approximately 12 GB Docker RAM and 15–20 GB disk space; for Spark/S3, 8 GB RAM; for all services together, 16 GB or more is advisable. These are planning estimates, not measured requirements. Hadoop/Hive images use amd64; ARM hosts may need emulation. Initial builds download Python dependencies, Java, Spark, matching Hadoop AWS jars, and optional Iceberg libraries. Ports bind only to localhost; credentials and disabled HDFS permissions are for an isolated classroom lab.

| Service | Address / purpose |
|---|---|
| JupyterLab | http://localhost:8888/lab?token=bigdata-lab |
| NameNode | http://localhost:9870 |
| YARN ResourceManager | http://localhost:8088 |
| MapReduce JobHistory | http://localhost:19888 |
| HiveServer2 | `hiveserver2:10000` internally; host 10000 |
| HiveServer2 Web UI | http://localhost:10002 |
| Hive Metastore | `metastore:9083` (internal) |
| PostgreSQL | `postgres:5432` (internal, Metastore metadata only) |
| Spark Master | http://localhost:8080 |
| Spark application UI | http://localhost:4040 (while driver is alive) |
| SeaweedFS | http://localhost:8333 (S3 API) |
| Iceberg catalog database | `catalog-db:5432` (optional, internal) |

## Architecture

```mermaid
flowchart LR
  J[JupyterLab] -->|PyHive| HS[HiveServer2]
  HS --> HMS[Hive Metastore]
  J -. Spark SQL catalog client .-> HMS
  HMS --> PG[(PostgreSQL)]
  HS --> Y[YARN / MapReduce]
  Y --> H[(HDFS)]
  J -->|PySpark driver| SP[Spark Master / workers]
  SP --> H
  SP --> O[(S3-compatible SeaweedFS)]
  SP -. optional Iceberg catalog .-> C[(Catalog PostgreSQL)]
```

The notebook is the Python driver in Spark client mode. Executors use the same Python/Spark runtime in separate containers. The standard Spark notebooks use temporary views. The shared-catalog experiment explicitly enables Hive support with matching Metastore client jars and connects directly to the remote service; HiveServer2 is independent of Spark. Iceberg uses a separate JDBC catalog and HadoopFileIO via S3A.

## Shared infrastructure and version choices

This package has a dedicated Compose project `bigdata-offline-spark41` and fresh named volumes. Stop the Chapter 7 stacks before starting it (host ports overlap). Run `make stop-all` from `../fundamentals-big-data-platform`. Do not use `reset` on older stacks to migrate data; this version regenerates the synthetic dataset and initializes the Hive 4.1 catalog from scratch.

Pinned teaching baseline: Spark/PySpark **4.1.0** (not the newest patch release), Java 17, Python 3.11, Hive and Hive Metastore **4.1.0**, Hadoop client **3.4.2**, Hadoop servers **3.5.0** (Java 17 server runtime), AWS SDK v2 **2.29.52** matching Hadoop 3.4.2, Iceberg **1.12.0** with the Spark 4.1 runtime, SeaweedFS 4.47 and PostgreSQL 16.6. Spark 4.1 defaults to ANSI SQL behavior; explicit schemas are used. Hadoop 3.5.0 is selected because Hive 4.1 needs Java 17 for its distributed task code; the official Hadoop 3.4.3 image used Java 11, while Hadoop 3.5.0 formally supports Java 17 on the server. MapReduce is selected for the historical Hive execution demo, not as the recommended modern engine. Spark is not an internal Hive 4 execution engine. The shared Hive Metastore experiment uses supported client version configuration and simple external Parquet tables. S3A uses the file committer for the local S3-compatible lab; no production committer guarantees are implied. Iceberg reuses the S3A client through HadoopFileIO, avoiding a second AWS SDK bundle in the shared runtime. S3FileIO is an alternative recommended by Iceberg for production S3 workloads. The runtime downloads required libraries; dependency resolution and real integration must be tested with Docker.

## Shared Hive catalog experiment

From the root, run `make hive-spark-up WORKERS=2`, `make seed-hdfs COUNT=20000`, then `make smoke-hive-spark`. Open notebook 11 from a fresh kernel. Both engines use the same metadata service but perform their own computations. Verify exact manifest totals in both directions. Stop the combined stack with `make down`. See the Hive lab README for details.

## Project structure

`docker-compose.yml` and `conf/` hold the common services; `runtime/` builds the Python/Jupyter/Spark image; `hive/` contains SQL and the Hive image extension; `scripts/` contains executable demos and health checks; `notebooks/` holds standard `.ipynb` files; `tests/` holds pure Python unit tests. Each lab directory contains its own guided README and a thin Makefile that delegates to the shared stack.

## Dataset and repeatability

`make seed-hdfs` / `make seed-s3` produce four headered CSV files of orders, a 50-row restaurant dimension, documents/log files and a manifest. `COUNT` is configurable, default 20,000; use 100,000 or more for experiments if resources permit. All examples use integer cents and exact manifest totals. Data is synthetic, deterministic and not a production benchmark. HDFS and S3 inputs are identical when seed and count match. Some lab-owned output paths are intentionally overwritten (see individual notebooks).

## Testing and clean up

`make smoke-all COUNT=2000` runs the core integration sequence and stops the stack afterward (it overwrites lab-owned outputs). `make test` runs deterministic pure Python unit tests inside Docker. `make smoke-hive`, `make smoke-hive-spark`, `make smoke-spark-hdfs`, `make smoke-spark-s3`, and `make smoke-iceberg` exercise real services when Docker is available. `make logs`, `make status` and the UIs help diagnose startup and query failures. `make down` keeps shared volumes; **`make reset` deletes HDFS, S3 and PostgreSQL volumes**. See [VALIDATION.md](VALIDATION.md) for what was actually checked at packaging time.

## References

- [Hive Docker documentation](https://hive.apache.org/docs/latest/admin/setting-up-hive-with-docker/)
- [Hive configuration properties](https://hive.apache.org/docs/latest/user/configuration-properties/)
- [Spark 4.1.0 documentation](https://spark.apache.org/docs/4.1.0/)
- [Spark RDD guide](https://spark.apache.org/docs/4.1.0/rdd-programming-guide.html)
- [Iceberg Spark configuration](https://iceberg.apache.org/docs/1.12.0/spark-configuration/)
- [Iceberg JDBC catalog](https://iceberg.apache.org/docs/1.12.0/jdbc/)

- [Spark 4.1 Hive Metastore compatibility](https://spark.apache.org/docs/4.1.0/sql-data-sources-hive-tables.html)
- [Hadoop 3.4.2 AWS dependency](https://hadoop.apache.org/docs/r3.4.2/index.html)
- [Iceberg multi-engine compatibility](https://iceberg.apache.org/multi-engine-support/)

- [Hive Java requirements](https://github.com/apache/hive#java)
- [Hadoop 3.5.0 release and Java 17 support](https://hadoop.apache.org/docs/r3.5.0/)

- [Iceberg S3A FileSystem integration](https://iceberg.apache.org/docs/latest/aws/#hadoop-s3a-filesystem)
