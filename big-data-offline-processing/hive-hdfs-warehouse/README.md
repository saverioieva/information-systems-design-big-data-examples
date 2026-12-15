# Apache Hive on HDFS — distributed SQL

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run commands from this lab directory unless otherwise indicated.

## What this example demonstrates

Real HiveServer2, remote Hive Metastore backed by PostgreSQL, HDFS data and MapReduce execution on YARN. SQL queries are submitted from JupyterLab through PyHive. MapReduce is explicitly selected to match the supplied lecture's demo; it is deprecated, not the recommended engine for new production Hive deployments.

## Quick learning path

```bash
make up
make seed COUNT=20000
make setup
make test
# optional: make formats (multiple distributed jobs)
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) and run [01-hive-fundamentals.ipynb](../notebooks/01-hive-fundamentals.ipynb) and [02-hive-storage-formats.ipynb](../notebooks/02-hive-storage-formats.ipynb). `make notebook` runs notebook 01 without a browser. Use `make -C .. run-notebook NOTEBOOK=02-hive-storage-formats.ipynb` for notebook 02.

## Architecture

```mermaid
flowchart LR
 J[JupyterLab / PyHive] --> HS[HiveServer2]
 HS --> M[Hive Metastore]
 M --> P[(PostgreSQL)]
 HS --> Y[YARN / MapReduce]
 Y --> H[(HDFS)]
```

## Complete walkthrough

1. `make setup` creates external tables `ftgo.orders_csv` and `ftgo.restaurants` over HDFS files. Observe `DESCRIBE FORMATTED`; files are not copied merely by defining an external table.
2. Notebook 01 checks exact count and delivered revenue against the manifest; executes a join, group-by, and EXPLAIN. Observe jobs in ResourceManager (8088), and completed tasks in JobHistory (19888). PyHive communicates with HiveServer2 using Thrift/NOSASL on internal port 10000.
3. Notebook 02 writes managed ORC and Parquet tables and a bucketed ORC table. It recreates only its three lab-owned managed tables, then checks row counts. Use `SHOW PARTITIONS` and `DESCRIBE FORMATTED` to inspect metadata, and HDFS file listing/size to inspect actual files. Hive bucketing is a logical physical layout; do not assume one file per bucket under all execution engines and configurations.
4. Exercise: compare a query with and without a partition filter; discuss projection, pruning and overhead. Drop/recreate only the external table and verify input files remain. Do not drop unrelated tables. Use `make -C .. logs` if a job fails.

## What to inspect

`../hive/sql/`, `../scripts/hive_client.py`, `../scripts/hive_demo.py`, `../hive/conf/`. The remote metastore persists metadata in PostgreSQL; actual table data is in HDFS. For CLI comparison: `docker compose --profile hadoop --profile hive exec hiveserver2 beeline -u 'jdbc:hive2://hiveserver2:10000/default;auth=noSasl' -n hive` from parent directory.

## Testing and cleanup

`make test` verifies exact counts and delivered revenue via Hive. `make down` stops Hive and Hadoop (retains data). Run `make -C .. down` to stop the entire stack, including JupyterLab. Parent `make reset` destroys shared data. Notebooks use a small synthetic dataset. The lab selects the legacy MapReduce execution path to make the individual distributed jobs visible.

## Shared catalog: Hive and Spark SQL

After studying Spark SQL, return to this optional second experiment. It uses HiveServer2 4.1.0 and Spark SQL 4.1.0 as independent engines. Spark uses a remote Hive Metastore 4.1.0 client (matching jars downloaded on the driver's first use). Both engines use the same HDFS and catalog; PostgreSQL stores metadata only. Hive-on-Spark as an internal engine is not available in Hive 4. MapReduce is enabled here only to observe the historical execution path.

```bash
make up-shared WORKERS=2
make seed COUNT=20000
make test-shared
```

Run [11-hive-spark-interoperability.ipynb](../notebooks/11-hive-spark-interoperability.ipynb) in a fresh kernel, or `make notebook-shared`. First Hive creates a nontransactional external Parquet table and writes the data; Spark reads it by name. Then Spark writes compatible Parquet files, registers another external table via the same Metastore, and Hive reads it by name. Verify exact row counts and delivered revenue against the manifest in both engines. Inspect the YARN and Spark UIs separately. Tables and paths are dedicated to this demo; do not write concurrently or assume general Hive ACID interoperability. The catalog is not an execution engine. The first use needs Maven access and both stacks need sufficient RAM. `make -C .. down` stops the entire stack without deleting volumes.

- [Spark 4.1 Hive table integration](https://spark.apache.org/docs/4.1.0/sql-data-sources-hive-tables.html)

See [chapter validation notes](../VALIDATION.md) for completed static/unit checks and integration checks still required on a Docker host.
