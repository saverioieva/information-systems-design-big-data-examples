# Apache Hive on HDFS — distributed SQL

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run commands from this lab directory unless otherwise indicated.

## What this example demonstrates

Real HiveServer2, remote Hive Metastore backed by PostgreSQL, HDFS data and MapReduce execution on YARN. SQL queries are submitted from JupyterLab through PyHive. The lab uses MapReduce to illustrate distributed SQL execution; modern Hive uses Tez by default.

## Quick learning path

```bash
make up
make seed COUNT=20000
make setup
make test
# optional: make formats (multiple distributed jobs)
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) and run [01-hive-fundamentals.ipynb](notebooks/01-hive-fundamentals.ipynb) and [02-hive-storage-formats.ipynb](notebooks/02-hive-storage-formats.ipynb). `make notebook` runs notebook 01 without a browser. Use `make -C ../shared run-notebook NOTEBOOK=02-hive-storage-formats.ipynb` for notebook 02.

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
2. Notebook 01 checks exact count and delivered revenue against the manifest; executes a join, group-by, and EXPLAIN. Observe jobs in ResourceManager (8088), and completed tasks in JobHistory (19888).
3. Notebook 02 writes managed ORC and Parquet tables and a bucketed ORC table. It recreates only its three lab-owned managed tables, then checks row counts. Use `SHOW PARTITIONS` and `DESCRIBE FORMATTED` to inspect metadata, and HDFS file listing/size to inspect actual files. Hive bucketing is a logical physical layout; do not assume one file per bucket under all execution engines and configurations.
4. Notebook 02 compares EXPLAIN plans with and without a partition filter and checks the filtered ORC revenue against CSV. Discuss projection, pruning and overhead. Exercise: Drop/recreate only the external table and verify input files remain. Do not drop unrelated tables. Use `make -C ../shared logs` if a job fails.

## What to inspect

`../shared/hive/sql/`, `../shared/scripts/hive_client.py`, `../shared/scripts/hive_demo.py`, `../shared/hive/conf/`. The remote metastore persists metadata in PostgreSQL; actual table data is in HDFS. For CLI comparison: `docker compose --profile hadoop --profile hive exec hiveserver2 beeline -u 'jdbc:hive2://hiveserver2:10000/default;auth=noSasl' -n hive` from `../shared/`.

## Testing and cleanup

`make test` verifies exact counts and delivered revenue via Hive. `make down` stops Hive and Hadoop (retains data). Run `make -C ../shared down` to stop the entire stack, including JupyterLab. `make -C ../shared reset` destroys shared data. Notebooks use a small synthetic dataset.

For the separate interoperability experiment after Spark SQL, see [Hive and Spark Shared Catalog](../hive-spark-shared-catalog/).
