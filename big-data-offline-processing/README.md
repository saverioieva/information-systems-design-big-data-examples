# Distributed Data Processing and Analytics

Chapter 8 of **Information Systems Design and Big Data** (A.Y. 2026/27). Hands-on HiveQL and PySpark on real distributed services, with JupyterLab as the unified notebook environment. The seven guided labs use a shared Compose stack and the same deterministic FTGO dataset. Each lab has its own entry-point Makefile; start only the required services. Complete [Chapter 7](../fundamentals-big-data-platform/README.md) first.

## Quick learning path

Run commands from the selected lab directory, not from the chapter root. Start one lab at a time; follow its README for prerequisites and notebook order. Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) immediately after startup and navigate to `<lab-name>/notebooks/`. Run cells individually during lectures.

| Order | Lab | Notebook order | Main experiment |
|---|---|---|---|
| 1 | [Hive on HDFS](hive-hdfs-warehouse/) | 01, 02 | External CSV, managed ORC/Parquet, partitioning and bucketing |
| 2 | [Hive on Object Storage](hive-object-storage/) | 12, 13 | S3A, external columnar tables and HDFS comparison |
| 3 | [Spark RDD](spark-rdd-fundamentals/) | 00, 03, 14, 04, 15 | Deployment modes, RDDs, FTGO analytics, runtime and storage comparison |
| 4 | [Spark DataFrames and SQL](spark-dataframes-sql/) | 05, 06, 07, 08 | Schemas, SQL, plans and storage portability |
| 5 | [Hive and Spark Shared Catalog](hive-spark-shared-catalog/) | 09 | Independent engines sharing metadata and Parquet |
| 6 | [Iceberg Lakehouse](spark-iceberg-lakehouse/) | 10 | Snapshots, schema evolution and time travel |
| 7 | [FTGO Capstone](data-engineering-capstone/) | 11 | Data quality and reusable analytical features |

For example, begin with:

```bash
cd hive-hdfs-warehouse
make up
make seed COUNT=20000
make setup
```

Open notebook 01, then 02. Follow the individual guide for monitoring and cleanup. The RDD lab uses `make up-deployment WORKERS=2` for notebook 00; the Iceberg notebook creates its own small dataset. Storage comparison notebooks require both stores seeded identically. Do not run every alternative startup command in succession.

Stop Spark sessions and shut down kernels before switching notebooks. Use `make -C ../shared down` from a lab to stop the entire chapter stack between labs when resources are limited; volumes are preserved. Headless execution and smoke tests are separate from the interactive learning path.

## Requirements and services

Docker Engine/Desktop with Compose v2 and Make. No local Python, Java, AWS account or external data. For Hive/Hadoop, allow approximately 12 GB Docker RAM and 15–20 GB disk space; for Spark/S3, 8 GB RAM; for all services together, 16 GB or more is advisable. Hadoop/Hive images use amd64; ARM hosts may need emulation. Internet access is required for the initial setup. Ports bind only to localhost; credentials and disabled HDFS permissions are for an isolated classroom lab.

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
  Y --> O[(S3-compatible SeaweedFS)]
  HS --> O
  J -->|PySpark driver| SP[Spark Master / workers]
  SP --> H
  SP --> O[(S3-compatible SeaweedFS)]
  SP -. optional Iceberg catalog .-> C[(Catalog PostgreSQL)]
```

In interactive Spark client mode the notebook hosts the Python driver. The deployment demo also shows local execution and YARN cluster mode, where the driver runs inside YARN. Executors use the same Python/Spark runtime in separate containers. The standard Spark notebooks use temporary views. The shared-catalog experiment explicitly enables Hive support and connects directly to the remote Metastore; HiveServer2 is independent of Spark. Iceberg uses a separate JDBC catalog and HadoopFileIO via S3A.

## Technology stack

| Component | Version |
|---|---|
| Spark / PySpark | 4.1.0 |
| Hive / Hive Metastore | 4.1.0 |
| Hadoop servers | 3.5.0 |
| Hadoop client | 3.4.2 |
| Iceberg | 1.12.0 |
| Java | 17 |
| Python | 3.11 |
| SeaweedFS | 4.47 |
| PostgreSQL | 16.6 |

All services run through Docker. Stop the Chapter 7 stacks before starting this chapter to avoid port conflicts (`make stop-all` from `../fundamentals-big-data-platform`).

## Project structure

Each lab directory contains its guided README, notebooks and a Makefile. The shared directory contains Compose, configuration, datasets, runtime images, Hive SQL, scripts and tests. See [shared infrastructure](shared/README.md).

## Dataset and repeatability

Run shared Make targets from `shared/`.

`make seed-hdfs` / `make seed-s3` produce four headered CSV files of orders, a 50-row restaurant dimension, documents/log files and a manifest. `COUNT` is configurable, default 20,000; use 100,000 or more for experiments if resources permit. All examples use integer cents and exact manifest totals. Data is synthetic, deterministic and not a production benchmark. HDFS and S3 inputs are identical when seed and count match. Some lab-owned output paths are intentionally overwritten (see individual notebooks).

## Testing and clean up

`make smoke-hive`, `make smoke-hive-s3`, `make smoke-hive-spark`, `make smoke-spark-hdfs`, `make smoke-spark-s3`, and `make smoke-iceberg` exercise real services when Docker is available. `make logs`, `make status` and the UIs help diagnose startup and query failures. `make down` keeps shared volumes; **`make reset` deletes HDFS, S3 and PostgreSQL volumes**.

## References

- [Hive Docker documentation](https://hive.apache.org/docs/latest/admin/setting-up-hive-with-docker/)
- [Hive configuration properties](https://hive.apache.org/docs/latest/user/configuration-properties/)
- [Spark 4.1.0 documentation](https://spark.apache.org/docs/4.1.0/)
- [Spark RDD guide](https://spark.apache.org/docs/4.1.0/rdd-programming-guide.html)
- [Iceberg Spark configuration](https://iceberg.apache.org/docs/1.12.0/spark-configuration/)
- [Iceberg JDBC catalog](https://iceberg.apache.org/docs/1.12.0/jdbc/)


- [Hive Java requirements](https://github.com/apache/hive#java)
- [Hadoop 3.5.0 release and Java 17 support](https://hadoop.apache.org/docs/r3.5.0/)

- [Iceberg S3A FileSystem integration](https://iceberg.apache.org/docs/latest/aws/#hadoop-s3a-filesystem)
