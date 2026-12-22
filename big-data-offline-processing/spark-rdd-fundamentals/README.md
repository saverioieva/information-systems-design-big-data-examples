# Spark RDD and Distributed Execution

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run all commands from this lab directory unless otherwise indicated.

## Quick Start

Start the infrastructure for the introductory deployment demonstration:

```bash
make up-deployment WORKERS=2
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), navigate to `spark-rdd-fundamentals/notebooks/`, and open **[00-spark-deployment-modes.ipynb](notebooks/00-spark-deployment-modes.ipynb)**. No dataset is required yet.

Run cells individually during the lecture, not Run All. Stop each Spark session with `spark.stop()` and shut down its kernel before switching notebooks. Follow the experiments below in the listed order, not numerical notebook order.

| Experiment | Notebook |
|---|---|
| 1. Deployment modes | [00](notebooks/00-spark-deployment-modes.ipynb) |
| 2. RDD programming | [03](notebooks/03-spark-rdd.ipynb) |
| 3. FTGO analytics | [14](notebooks/14-spark-rdd-ftgo.ipynb) |
| 4. Runtime behavior | [04](notebooks/04-spark-execution.ipynb) |
| 5. HDFS versus S3 | [15](notebooks/15-spark-rdd-storage.ipynb) |

## Learning objectives and architecture

- Configure PySpark 4.1.0 using native APIs and distinguish cluster manager from driver placement.
- Inspect partitions, lazy evaluation, lineage, actions and shuffle.
- Compute delivered revenue from the same FTGO dataset used in Chapter 7.
- Observe caching, scheduling and runtime metrics; compare HDFS and object storage with the same computation.

In Standalone client mode the driver runs in JupyterLab, the Spark Master allocates resources, and workers launch executors. The driver communicates directly with executors, which access storage independently.

```mermaid
flowchart LR
  D[Driver / JupyterLab] --> M[Spark Master]
  M --> W[Workers / executors]
  D <--> W
  W --> H[HDFS]
  W --> S[SeaweedFS S3]
```

Standalone, YARN and Kubernetes are cluster managers, not storage formats. Kubernetes is not implemented in this lab.

## Experiment 1 — Deployment modes

Use the infrastructure started in Quick Start. In notebook 00, inspect the native `SparkSession.builder` configuration for each of the first three modes and the explicit `spark-submit --master yarn --deploy-mode cluster` command for the fourth.

| Mode | Cluster manager | Driver | Tasks |
|---|---|---|---|
| `local[4]` | None | Jupyter | Jupyter |
| Standalone client | Spark Master | Jupyter | Spark workers |
| YARN client | YARN | Jupyter | NodeManager containers |
| YARN cluster | YARN | ApplicationMaster container | NodeManager containers |

All four compute the sum of integers 1 through 12 (78). Compare actual hostnames, Python process IDs, application IDs and partition contents. Task placement is not guaranteed to use every worker. Inspect the live UI before stopping each session. If JVM configuration persists between modes, restart the kernel and rerun imports and the desired section. Cluster-mode results are retrieved through WebHDFS from a unique HDFS path. Standalone cluster deploy mode does not support Python applications.

Keep these interfaces available:

- [Spark Master UI](http://localhost:8080): workers and allocated resources.
- [Spark Application UI](http://localhost:4040): jobs, stages, tasks, executors and storage while the client driver runs.
- [YARN ResourceManager](http://localhost:8088): YARN applications and cluster-mode tracking links.
- [HDFS NameNode](http://localhost:9870): files and DataNodes.

For completed YARN applications use `make -C ../shared job-logs APP_ID=<application_id>` (subject to log availability). The MapReduce HistoryServer is not a Spark History Server.

## Experiment 2 — RDD programming model

After finishing the deployment experiment, stop its session and kernel. Switch to Standalone with HDFS and prepare the dataset:

```bash
make up WORKERS=2
make seed COUNT=20000
```

This HDFS-only startup disables NodeManagers; do not use it while running YARN demonstrations. Reopen [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) if necessary and open [03-spark-rdd.ipynb](notebooks/03-spark-rdd.ipynb).


| Steps | Observe |
|---|---|
| 01–03 | SparkSession, SparkContext, logical partitions |
| 04–05 | Lazy lineage, no job for the simple transformation chain before an action, execution on collect |
| 06–09 | `map`, `filter`, `flatMap`, `union`; records in each partition before and after |
| 10 | Shuffle by key, partition layout and lineage |
| 11–12, 21 | `count`, `take`, `first`, `collect`, `top`, `takeOrdered`, `reduce`, `foreach`, `saveAsTextFile` |
| 13–16 | Pair RDD, `groupByKey`, `reduceByKey`, illustrative local aggregation |
| 17–21 | HDFS text, tokens, mapped pairs, aggregated results, persisted output |
| 22–28 | Inner/outer joins, distinct, intersection, subtract, sorting |
| 29 | FTGO log aggregation |
| 30–36 | Cache, unpersist, repartition, coalesce, partitionBy, broadcast, accumulator |
| 37 | Runtime monitoring and transition to notebook 04 |

Every small partition display uses `glom().collect()` and prints the actual data, not a precomputed illustration. It is an action and can trigger recomputation. Only use it on tiny datasets. Named job groups correlate demonstrations with Jobs and Stages in the Spark UI; a single action can launch more than one job. There is no assumption that a partition always resides on the same worker. `collect()` does not persist the RDD on executors.

The Word Count result must be `big:2`, `data:4`, `cloud:2`. The final output is saved to a new lab-owned HDFS directory under `/curated/ch8-rdd-wordcount-*` and can be inspected with `hdfs dfs -ls` and `hdfs dfs -cat` from a configured Hadoop client. Each notebook execution prints its exact output path. Delete only your own output directories when no longer needed.


## Experiment 3 — Distributed FTGO analytics

Keep the Standalone/HDFS infrastructure and dataset from Experiment 2. Open [14-spark-rdd-ftgo.ipynb](notebooks/14-spark-rdd-ftgo.ipynb) with the HDFS backend.

Inspect CSV records, filter delivered orders, map to `(restaurant_id, amount_cents)` and aggregate with `reduceByKey`. Compare every restaurant total with an independent sequential CSV aggregation and the dataset manifest. Amounts are integer cents; only the small aggregated result is collected. This is the same analytical problem as the Chapter 7 MapReduce exercise and can also be expressed as a Hive or Spark SQL GROUP BY.

Optional command-line equivalent: `make ftgo-revenue`.

## Experiment 4 — Runtime behavior

Open [04-spark-execution.ipynb](notebooks/04-spark-execution.ipynb) on the same Standalone/HDFS stack. Compare `groupByKey().mapValues(sum)` and `reduceByKey()` using the same cached input, equal output partition counts, three alternating trials and verified equal results. Inspect actual shuffle read/write metrics in the Stages tab, partition sizes, cache lifecycle, broadcast and accumulators. The optional worker-loss experiment is disabled by default; enable only with two workers available and restore the worker count afterward. Do not assume a fixed speedup.

## Experiment 5 — HDFS versus object storage

Stop the previous session and kernel. Start both storage backends and seed them with identical deterministic data:

```bash
make up-both WORKERS=2
make seed-both COUNT=20000
```

Open [15-spark-rdd-storage.ipynb](notebooks/15-spark-rdd-storage.ipynb). Run the same WordCount and revenue transformations on both backends and verify equal results. HDFS uses block locations and replication; S3 uses object keys and HTTP requests. Compare input bytes, task counts, shuffle and durations in Spark UI, accounting for input splits and cache state.

Optional command-line equivalent: `make compare-storage`.

## Alternative infrastructure configurations

These are alternatives, not additional steps in the main learning path. Stop the shared stack with `make down` before an isolated experiment if needed; startup targets do not necessarily stop previously running services.

| Command | Infrastructure |
|---|---|
| `make up-local` | Jupyter only |
| `make up WORKERS=2` | Standalone + HDFS |
| `make up-yarn` | Hadoop/YARN + Jupyter |
| `make up-deployment WORKERS=2` | All four deployment modes |
| `make up-s3 WORKERS=2` | Standalone + S3 |
| `make up-both WORKERS=2` | Standalone + HDFS + S3 |

For an S3-only experiment:

```bash
make down
make up-s3 WORKERS=2
make seed-s3 COUNT=20000
make ftgo-revenue BACKEND=s3
```

Open notebook 14 with `backend = 's3'` if desired. The S3A runtime uses SeaweedFS; inputs are `s3a://raw/documents.txt` and `s3a://raw/orders/part-*.csv`. HDFS and YARN are not required for these reads. Notebooks 03 and 04 remain HDFS-oriented.

## Automated testing and command reference

Run tests only after starting and, where required, seeding the appropriate infrastructure.

| Command | Prerequisite / purpose |
|---|---|
| `make test-deployment` | `up-deployment`; test all four modes |
| `make notebook-deployment` | `up-deployment`; execute notebook 00 |
| `make test` | Standalone + seeded HDFS; WordCount and DataFrame smoke checks |
| `make notebook` | Standalone + seeded HDFS; execute notebook 03 |
| `make notebook-ftgo` | Standalone + seeded HDFS; execute notebook 14 |
| `make notebook-execution` | Standalone + seeded HDFS; execute notebook 04 |
| `make notebook-storage` | Both seeded stores; execute notebook 15 |
| `make doctor` | Inspect infrastructure without starting or deleting services |
| `make status` / `make logs` | Inspect shared services |

Executed notebook copies are written to `/tmp` inside Jupyter, not to the repository.

## Troubleshooting and cleanup

- If Jupyter is not running, start the required infrastructure first. Restart Jupyter to seed missing notebook copies; existing workspace notebooks are preserved and are not automatically overwritten by source updates.
- If Spark UI is unavailable, check the active driver and whether another kernel occupies port 4040. For YARN cluster mode use the application tracking link.
- If YARN submission fails, check `make doctor`, HDFS live DataNodes, YARN registered NodeManagers and the matching Python/PySpark runtime on workers. First submission may take longer because Spark distributes jars.
- If storage results differ, reseed both stores with the same COUNT. Allow sufficient Docker memory for both clusters.
- End sessions with `spark.stop()` and shut down kernels. `make down` stops the shared stack and preserves volumes. Do not reset volumes to diagnose connectivity or application failures.

See the [shared infrastructure guide](../shared/README.md) for additional diagnostics.

## References

- [Apache Spark 4.1.0 RDD Programming Guide](https://spark.apache.org/docs/4.1.0/rdd-programming-guide.html)
- [Spark Cluster Overview](https://spark.apache.org/docs/4.1.0/cluster-overview.html)
- [Spark on YARN](https://spark.apache.org/docs/4.1.0/running-on-yarn.html)

### Python functions on executors

The notebooks use explicit `lambda a, b: a + b` reductions and define the CSV parser in the notebook. Python functions imported from a local application package require that package on the executors (for example via `SparkContext.addPyFile` with a ZIP package). The local reference check `expected()` runs only on the driver. The CLI analytics script defines its parser inside the distributed computation setup so it can be serialized by value.
