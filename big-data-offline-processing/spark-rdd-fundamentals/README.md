# Spark RDD and Distributed Execution

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run commands from this lab directory unless otherwise indicated.

## What this example demonstrates

PySpark 4.1.0 in standalone client mode. The driver runs in JupyterLab and executors run in separate Spark worker containers. The two notebooks cover the RDD API **one operation at a time**, lazy evaluation, lineage, narrow and wide dependencies, actions, shuffle, storage and runtime behavior. The sample documents and logs use the FTGO dataset.

## Quick learning path

From this directory:

```bash
make up WORKERS=2
make seed COUNT=20000
make test
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), navigate to `notebooks/`, and open **[03-spark-rdd.ipynb](../notebooks/03-spark-rdd.ipynb)**. Run cells individually, not Run All, during the lecture. Keep [Spark UI](http://localhost:4040) and [Spark Master UI](http://localhost:8080) in separate tabs. The application UI is available while its driver is running. Stop the session and kernel before opening **[04-spark-execution.ipynb](../notebooks/04-spark-execution.ipynb)**.

## Notebook 03 — Interactive RDD walkthrough

| Slides | Steps | Observe |
|---|---|---|
| 16, 19–21 | 01–03 | SparkSession, SparkContext, logical partitions |
| 22–25 | 04–05 | Lazy lineage, no job for the simple transformation chain before an action, execution on collect |
| 26–27 | 06–09 | `map`, `filter`, `flatMap`, `union`; records in each partition before and after |
| 28–29 | 10 | Shuffle by key, partition layout and lineage |
| 30 | 11–12, 21 | `count`, `take`, `first`, `collect`, `top`, `takeOrdered`, `reduce`, `foreach`, `saveAsTextFile` |
| 31–34 | 13–16 | Pair RDD, `groupByKey`, `reduceByKey`, illustrative local aggregation |
| 35 | 17–21 | HDFS text, tokens, mapped pairs, aggregated results, persisted output |
| 36–37 | 22–28 | Inner/outer joins, distinct, intersection, subtract, sorting |
| — | 29 | FTGO log aggregation |
| 38–41 | 30–36 | Cache, unpersist, repartition, coalesce, partitionBy, broadcast, accumulator |
| 42–43 | 37 | Runtime monitoring and transition to notebook 04 |

Every small partition display uses `glom().collect()` and prints the actual data, not a precomputed illustration. It is an action and can trigger recomputation. Only use it on tiny datasets. Named job groups correlate demonstrations with Jobs and Stages in the Spark UI; a single action can launch more than one job. There is no assumption that a partition always resides on the same worker. `collect()` does not persist the RDD on executors.

The Word Count result must be `big:2`, `data:4`, `cloud:2`. The final output is saved to a new lab-owned HDFS directory under `/curated/ch8-rdd-wordcount-*` and can be inspected with `hdfs dfs -ls` and `hdfs dfs -cat` from a configured Hadoop client. Each notebook execution prints its exact output path. Delete only your own output directories when no longer needed.

## Notebook 04 — Runtime behavior

Compare `groupByKey().mapValues(sum)` and `reduceByKey()` with the same cached input, equal output partition counts, three alternating trials and verified equal results. Observe actual shuffle read/write metrics in the Stages tab rather than treating illustrative partial aggregates as bytes transferred. Observe partition sizes, cache lifecycle, broadcast and accumulators. Optional manual worker-loss experiment is disabled by default; enable it only with two workers available, and restore the worker count afterward. No guaranteed speedup or resilience claim is made from single-host Docker.

## Testing and cleanup

`make test` runs the existing distributed Word Count and DataFrame/HDFS smoke checks. For automated execution of the expanded notebooks (not an interactive demonstration):

```bash
make notebook
make notebook-execution
```

Both targets delegate to the chapter's `run-notebook` target. Executed notebook copies are written to `/tmp` inside the Jupyter container, not to the repository. End interactive sessions with `spark.stop()` and shut down the kernel. `make down` stops the shared stack and preserves volumes.

Reference: [Apache Spark 4.1.0 RDD Programming Guide](https://spark.apache.org/docs/4.1.0/rdd-programming-guide.html).

See [chapter validation notes](../VALIDATION.md) for completed static/unit checks and integration checks still required on a Docker host.
