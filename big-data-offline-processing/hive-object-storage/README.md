# Apache Hive on Object Storage — S3A and SeaweedFS

Part of [Chapter 8](../README.md). Run commands from this lab directory.

## Quick learning path

```bash
make up
make seed COUNT=20000
make test
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), then run
[12-hive-s3-fundamentals](notebooks/12-hive-s3-fundamentals.ipynb) and
[13-hive-hdfs-vs-s3](notebooks/13-hive-hdfs-vs-s3.ipynb). Alternatively use
`make notebook` for headless execution. `make setup` creates and populates the
same tables without running the verification queries. Notebook 12 and `make test`
also rebuild the output tables.

## Architecture

```mermaid
flowchart LR
 J[JupyterLab / PyHive] --> HS[HiveServer2]
 HS --> M[Hive Metastore]
 M --> P[(PostgreSQL)]
 HS --> Y[YARN / MapReduce]
 HS --> O[(SeaweedFS S3)]
 Y --> O
 Y --> H[(HDFS scratch and comparison input)]
```

Hive and YARN use S3A with the local SeaweedFS endpoint. The connector and AWS SDK
are resolved against each image's Hadoop runtime at build time. Spark is not
required. HDFS is still required for YARN staging, Hive scratch and the comparison.
The default Hive warehouse remains on HDFS; only the explicitly located tables
use S3. PostgreSQL stores metadata, not table rows.

| Table | Storage | Format | Partition |
|---|---|---|---|
| `ftgo.orders_csv` | HDFS | CSV | None |
| `ftgo_s3.orders_csv` | `s3a://raw/orders/` | CSV | None |
| `ftgo_s3.orders_orc` | `s3a://curated/hive-object-storage/orc/` | ORC | `order_date` |
| `ftgo_s3.orders_parquet` | `s3a://curated/hive-object-storage/parquet/` | Parquet | `order_date` |

## Experiments

1. Inspect `DESCRIBE FORMATTED` to see external table locations and formats.
2. Write partitioned ORC and Parquet using HiveQL dynamic partition inserts.
3. Inspect `SHOW PARTITIONS` and actual S3 keys using boto3. The latter is an
   inspection client, not the query engine.
4. Compare exact counts, delivered revenue and per-date counts against the
   deterministic manifest and the HDFS input. Compare filtered revenue and
   `EXPLAIN EXTENDED` plans with and without a partition predicate.
5. Discuss column projection, partition pruning, object prefixes, data locality
   and copy/delete rename semantics. This is not a controlled performance
   benchmark or a production S3 commit protocol.

## Cleanup and troubleshooting

`make down` stops the shared stack without deleting volumes. The setup and test
commands deliberately overwrite only the two lab-owned curated prefixes and
rebuild their partition metadata. Do not put unrelated objects there. Run
`make seed` again after changing COUNT to keep both inputs identical. Do not run
concurrent setup jobs. `make -C ../shared logs` shows service logs; YARN UI is
at http://localhost:8088. `make -C ../shared reset` deletes all shared volumes,
including notebook work. Notebook copies persist across ordinary restarts.

Initial builds require Maven Central access and additional disk space for the AWS
SDK. S3 credentials are classroom-only. See the [Hadoop S3A documentation](https://hadoop.apache.org/docs/current/hadoop-aws/tools/hadoop-aws/index.html).

### Infrastructure diagnostics

Run `make doctor` to inspect Docker resources, Compose configuration, service status, and Hadoop hostname resolution (when running). `make logs` shows recent shared-stack logs. These commands do not start services or delete data. See the [shared infrastructure guide](../shared/README.md) for restart and smoke-test guidance.
