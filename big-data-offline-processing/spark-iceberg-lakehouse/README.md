# Optional — Modern Data Lakehouse with Iceberg

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run commands from this lab directory unless otherwise indicated.

This optional extension uses Iceberg 1.12.0 with Spark 4.1.0. It illustrates the distinction between **Parquet file format** and **Iceberg table format**. Spark accesses S3 storage through HadoopFileIO (S3A) and uses a PostgreSQL-backed JDBC catalog.

## Quick learning path

```bash
make up
make seed
make test
```

Open [10-iceberg-lakehouse.ipynb](notebooks/10-iceberg-lakehouse.ipynb) in [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) using a **fresh kernel**. Spark extensions and catalog must be set before the SparkSession starts. `make notebook` executes it headlessly.

## Architecture

```mermaid
flowchart LR
 J[JupyterLab / Spark] --> C[Iceberg JDBC Catalog]
 C --> P[(PostgreSQL table pointers)]
 J --> F["HadoopFileIO (S3A)"]
 F --> S[(SeaweedFS: metadata + Parquet)]
```

## Complete walkthrough

1. Create a namespace and a lab table; insert two orders. The notebook only drops its own `lake.ftgo.orders_demo` table with PURGE for repeatability.
2. Read the initial snapshot ID. Add a column and update one row. Query the current table and the earlier snapshot with `VERSION AS OF`.
3. Inspect metadata tables and S3 objects. Observe that snapshots are table-level metadata and not a property of the Parquet file format itself. The catalog coordinates table pointer commits; ordinary files alone do not provide this semantic.
4. Exercise: append a new row and compare the three snapshots; discuss retention and snapshot expiration without deleting historical files.

## Testing and cleanup

`make test` creates a separate `lake.ftgo.smoke` table, checks current and previous exact totals, then stops the Spark session. `make down` keeps catalog and object volumes; `make -C ../shared reset` destroys all shared chapter volumes, including HDFS, S3 and PostgreSQL; use only for deliberate cleanup.

### Infrastructure diagnostics

Run `make doctor` to inspect Docker resources, Compose configuration, service status, and Hadoop hostname resolution (when running). `make logs` shows recent shared-stack logs. These commands do not start services or delete data. See the [shared infrastructure guide](../shared/README.md) for restart and smoke-test guidance.
