# Optional — Modern Data Lakehouse with Iceberg

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run commands from this lab directory unless otherwise indicated.

This optional extension uses Iceberg 1.12.0 with Spark 4.1.0. It illustrates the distinction between **Parquet file format** and **Iceberg table format**. The design uses Spark + HadoopFileIO (S3A) + PostgreSQL-backed JDBC catalog; REST catalog and Trino were deliberately left out to reduce service and version complexity.

## Quick learning path

```bash
make up
make seed
make test
```

Open [09-iceberg-lakehouse.ipynb](../notebooks/09-iceberg-lakehouse.ipynb) in [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) using a **fresh kernel**. Spark extensions and catalog must be set before the SparkSession starts. `make notebook` executes it headlessly.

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

`make test` creates a separate `lake.ftgo.smoke` table, checks current and previous exact totals, then stops the Spark session. `make down` keeps catalog and object volumes; `make -C .. reset` destroys all shared chapter volumes, including HDFS, S3 and PostgreSQL; use only for deliberate cleanup. Single-host demo; no claim of production concurrency, cross-engine interoperability or high availability. Integration needs local Docker verification.

See [chapter validation notes](../VALIDATION.md) for completed static/unit checks and integration checks still required on a Docker host.
