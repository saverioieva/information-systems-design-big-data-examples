# Hive and Spark SQL — Shared Catalog

Part of [Chapter 8](../README.md). Run commands from this lab directory.

## Quick learning path

After studying Hive and Spark SQL, run this optional standalone lab. No running Hive lab or previously seeded data is required. It uses HiveServer2 4.1.0 and Spark SQL 4.1.0 as independent engines. Spark connects directly to the remote Hive Metastore. Both engines use the same HDFS and catalog; PostgreSQL stores metadata only. Hive-on-Spark as an internal engine is not available in Hive 4. MapReduce is enabled here only to observe the historical execution path.

```bash
make up WORKERS=2
make seed COUNT=20000
make test
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) and run [09-hive-spark-interoperability.ipynb](notebooks/09-hive-spark-interoperability.ipynb) in a fresh kernel, or `make notebook`. First Hive creates a nontransactional external Parquet table and writes the data; Spark reads it by name. Then Spark writes compatible Parquet files, registers another external table via the same Metastore, and Hive reads it by name. Verify exact row counts and delivered revenue against the manifest in both engines. Inspect the YARN and Spark UIs separately. Tables and paths are dedicated to this demo; do not write concurrently or assume general Hive ACID interoperability. The catalog is not an execution engine. Internet access is required on first use. `make down` stops the entire stack without deleting volumes.

- [Spark 4.1 Hive table integration](https://spark.apache.org/docs/4.1.0/sql-data-sources-hive-tables.html)

### Infrastructure diagnostics

Run `make doctor` to inspect Docker resources, Compose configuration, service status, and Hadoop hostname resolution (when running). `make logs` shows recent shared-stack logs. These commands do not start services or delete data. See the [shared infrastructure guide](../shared/README.md) for restart and smoke-test guidance.
