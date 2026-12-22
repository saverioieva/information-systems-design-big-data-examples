# Spark RDD and Distributed Execution

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run commands from this lab directory unless otherwise indicated.

## What this example demonstrates

PySpark 4.1.0, with an introductory comparison of local, Standalone client, YARN client and YARN cluster modes. The main RDD walkthrough uses Standalone client mode. The driver runs in JupyterLab and executors run in separate Spark worker containers. The two notebooks cover the RDD API **one operation at a time**, lazy evaluation, lineage, narrow and wide dependencies, actions, shuffle, storage and runtime behavior. The sample documents and logs use the FTGO dataset.

## Introductory experiment — deployment modes

Start the required services before opening [Notebook 00](notebooks/00-spark-deployment-modes.ipynb):

```bash
make up-deployment WORKERS=2
```

Open JupyterLab and run each of the four sections separately. No seed is required.
The first three sections explicitly create native `SparkSession.builder` sessions
with `master("local[4]")`, `master("spark://spark-master:7077")` and `master("yarn")`.
Inspect the live UI before running each `spark.stop()` cell. Start with a fresh
kernel; if JVM configuration persists between modes, restart the kernel and rerun
the imports and the desired section. The final section shows the full native
`spark-submit --master yarn --deploy-mode cluster` command and retrieves its result.
No custom submission helper is used in the teaching notebook. It prints actual
driver and Python task process hostnames, PIDs, application IDs and partition contents.

| Mode | Cluster manager | Driver location | Task location |
|---|---|---|---|
| `local[4]` | None | Jupyter | Jupyter |
| Standalone client | Spark Master | Jupyter | Spark workers |
| YARN client | YARN | Jupyter | NodeManager containers |
| YARN cluster | YARN | ApplicationMaster container | NodeManager containers |

All four compute the sum of integers 1 through 12 (78). The cluster-mode result
is written to a unique HDFS path and retrieved via WebHDFS. Standalone cluster
mode is not supported for Python applications. The notebook kernel itself is
not a remote driver in cluster mode.

For individual infrastructure choices, `make up-local` starts Jupyter only,
`make up WORKERS=2` starts Standalone with HDFS, and `make up-yarn` starts
Hadoop/YARN and Jupyter. These targets do not stop previously running services.
Use `make down` between isolated experiments if needed. Do not run `make up`
while testing YARN: the HDFS-only target disables NodeManagers.

Use [Spark Master UI](http://localhost:8080) and [YARN UI](http://localhost:8088)
to inspect applications. The Spark application UI is live only while the driver
runs; the MapReduce HistoryServer is not a Spark History Server. For YARN logs,
run `make -C ../shared job-logs APP_ID=<application_id>` after completion.
The first YARN submission may take longer because Spark distributes its jars.
The Hadoop worker image now includes managed CPython 3.11 to match Jupyter.
Allow sufficient Docker memory for both clusters, or start them separately.

`make test-deployment` runs all four submissions without a browser;
`make notebook-deployment` executes the notebook automatically (without pauses for UI inspection). Both require
`make up-deployment` first. The original RDD walkthrough remains Standalone-only.

## Quick learning path

From this directory:

```bash
make up WORKERS=2
make seed COUNT=20000
make test
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), navigate to `spark-rdd-fundamentals/notebooks/`, and open **[03-spark-rdd.ipynb](notebooks/03-spark-rdd.ipynb)**. Run cells individually, not Run All, during the lecture. Keep [Spark UI](http://localhost:4040) and [Spark Master UI](http://localhost:8080) in separate tabs. The application UI is available while its driver is running. Stop the session and kernel before opening **[04-spark-execution.ipynb](notebooks/04-spark-execution.ipynb)**.

## Notebook 03 — Interactive RDD walkthrough

| Slides | Steps | Observe |
|---|---|---|
| 15, 18–20 | 01–03 | SparkSession, SparkContext, logical partitions |
| 21–24 | 04–05 | Lazy lineage, no job for the simple transformation chain before an action, execution on collect |
| 25–26 | 06–09 | `map`, `filter`, `flatMap`, `union`; records in each partition before and after |
| 27–28 | 10 | Shuffle by key, partition layout and lineage |
| 29 | 11–12, 21 | `count`, `take`, `first`, `collect`, `top`, `takeOrdered`, `reduce`, `foreach`, `saveAsTextFile` |
| 30–33 | 13–16 | Pair RDD, `groupByKey`, `reduceByKey`, illustrative local aggregation |
| 34 | 17–21 | HDFS text, tokens, mapped pairs, aggregated results, persisted output |
| 35–36 | 22–28 | Inner/outer joins, distinct, intersection, subtract, sorting |
| — | 29 | FTGO log aggregation |
| 37–40 | 30–36 | Cache, unpersist, repartition, coalesce, partitionBy, broadcast, accumulator |
| 41–42 | 37 | Runtime monitoring and transition to notebook 04 |

Every small partition display uses `glom().collect()` and prints the actual data, not a precomputed illustration. It is an action and can trigger recomputation. Only use it on tiny datasets. Named job groups correlate demonstrations with Jobs and Stages in the Spark UI; a single action can launch more than one job. There is no assumption that a partition always resides on the same worker. `collect()` does not persist the RDD on executors.

The Word Count result must be `big:2`, `data:4`, `cloud:2`. The final output is saved to a new lab-owned HDFS directory under `/curated/ch8-rdd-wordcount-*` and can be inspected with `hdfs dfs -ls` and `hdfs dfs -cat` from a configured Hadoop client. Each notebook execution prints its exact output path. Delete only your own output directories when no longer needed.

## Notebook 04 — Runtime behavior

Compare `groupByKey().mapValues(sum)` and `reduceByKey()` with the same cached input, equal output partition counts, three alternating trials and verified equal results. Observe actual shuffle read/write metrics in the Stages tab rather than treating illustrative partial aggregates as bytes transferred. Observe partition sizes, cache lifecycle, broadcast and accumulators. Optional manual worker-loss experiment is disabled by default; enable it only with two workers available, and restore the worker count afterward. Compare observed results rather than assuming a fixed speedup.

## Testing and cleanup

`make test` runs the existing distributed Word Count and DataFrame/HDFS smoke checks. For automated execution of the expanded notebooks (not an interactive demonstration):

```bash
make notebook
make notebook-execution
```

Both targets delegate to the chapter's `run-notebook` target. Executed notebook copies are written to `/tmp` inside the Jupyter container, not to the repository. End interactive sessions with `spark.stop()` and shut down the kernel. `make down` stops the shared stack and preserves volumes.

Reference: [Apache Spark 4.1.0 RDD Programming Guide](https://spark.apache.org/docs/4.1.0/rdd-programming-guide.html).

### Infrastructure diagnostics

Run `make doctor` to inspect Docker resources, Compose configuration, service status, and Hadoop hostname resolution (when running). `make logs` shows recent shared-stack logs. These commands do not start services or delete data. See the [shared infrastructure guide](../shared/README.md) for restart and smoke-test guidance.

## Architecture and storage choices

The driver in JupyterLab submits tasks directly to executors; the Spark Master
allocates resources and workers launch executors. Executors read HDFS or S3A
independently. The HDFS-only startup does not require YARN or HistoryServer.

```mermaid
flowchart LR
  D[Driver / JupyterLab] --> M[Spark Master]
  M --> W[Workers / executors]
  D <--> W
  W --> H[HDFS]
  W --> S[SeaweedFS S3]
```

Standalone, YARN and Kubernetes are alternative cluster managers, not storage
formats. The introductory deployment notebook compares Standalone and YARN;
the storage comparison uses Standalone to keep the cluster manager fixed.

## FTGO analytics: from Chapter 7 MapReduce to RDDs

After the HDFS quick start, run `make ftgo-revenue`. Open
[Notebook 14](notebooks/14-spark-rdd-ftgo.ipynb) to inspect actual input records,
filter delivered orders, map to `(restaurant_id, amount_cents)` and aggregate
with `reduceByKey`. The result is checked against an independent sequential CSV
aggregation and the dataset manifest. Amounts are integer cents. Only the small
restaurant-level result is collected; the full order dataset stays distributed.
This is equivalent to the Chapter 7 delivered-revenue MapReduce exercise and
can also be expressed as a Hive or Spark SQL GROUP BY.

## Object storage only

On a fresh stack (or after `make down`, which preserves volumes):

```bash
make up-s3 WORKERS=2
make seed-s3 COUNT=20000
make ftgo-revenue BACKEND=s3
```

No HDFS or YARN service is required for these RDD reads. The existing Spark
runtime contains the S3A connector and uses the SeaweedFS endpoint. The input
paths are `s3a://raw/documents.txt` and `s3a://raw/orders/part-*.csv`.
Notebook 14 can also run with `backend = 's3'`. Its result is collected, not
written to HDFS. The original notebooks 03 and 04 remain HDFS-oriented.

## Controlled HDFS versus S3 experiment

```bash
make up-both WORKERS=2
make seed-both COUNT=20000
make compare-storage
```

Open [Notebook 15](notebooks/15-spark-rdd-storage.ipynb). The same WordCount and
revenue transformations run on both backends. Both use the deterministic FTGO
seed and verify every restaurant total. HDFS uses block locations and replication;
S3 uses object keys and HTTP requests. Compare input bytes, task counts, shuffle
and durations in the Spark UI. Do not infer a fixed performance advantage from
one small run; input splits, cache state and network conditions matter.

For automated execution use `make notebook-ftgo` (HDFS) and
`make notebook-storage` (both stores). If Jupyter was already running before
adding these notebooks, restart its container to seed missing notebook copies;
existing student notebooks are preserved.

## Diagnostics

Use `make doctor`, `make status` and `make logs` to inspect the shared stack.
If Spark UI is unavailable, check that the driver is still running and that
another kernel has not occupied port 4040. If results differ from the manifest,
reseed the required stores with the same COUNT before retrying. Do not reset
volumes to diagnose connectivity or application failures.
