# Decoupled Storage and Compute

A distributed Spark job reads data from persistent S3-compatible storage, computes restaurant revenue and writes an analytical report back to storage. Start and remove compute clusters independently of the object store, then verify that the input and results remain accessible.

## Learning goals

- Distinguish the lifecycle of persistent storage from that of compute resources.
- Identify the Spark driver, master, workers and executors in a standalone cluster.
- Observe remote storage access through the Hadoop S3A connector.
- Verify analytical results against the generated manifest before and after recreating compute.

## Architecture

```mermaid
flowchart TD
  D[Jupyter container / Spark driver] -->|Register application| M[Spark Master]
  M --> W1[Worker 1 / executors]
  M --> W2[Worker 2 / executors]
  D <-->|S3 API / S3A| S[SeaweedFS S3]
  W1 <-->|S3A read and write| S
  W2 <-->|S3A read and write| S
  S --> R[(raw input)]
  S --> P[(reports output)]
  S --> V[(Persistent volume)]
```

| Component | Role |
| --- | --- |
| `jupyter` | Hosts the job client and Spark driver, as well as the notebook used to inspect results. |
| `spark-master` | Manages standalone cluster resources and registers applications/workers. |
| `spark-worker` | Executes Spark workloads; each worker advertises 2 cores and 2 GiB of memory. |
| `seaweedfs` | Stores the input CSVs and output report independently of Spark. |

Spark runs in client mode: the driver runs inside the Jupyter container, not the master. Executors access objects directly via S3A. Spark and Hadoop clients are installed in the shared runtime. This is a local example of manual compute lifecycle management, not a managed serverless warehouse or an autoscaling benchmark.

## Source code

| File | Purpose |
| --- | --- |
| [Makefile](Makefile) | Storage and compute lifecycle commands. |
| [Shared Compose file](../shared/docker-compose.yml) | S3, Jupyter, Spark master and scalable worker definitions. |
| [Runtime Dockerfile](../shared/runtime/Dockerfile) | Python, Java, Spark and compatible S3A dependencies. |
| [Spark session](../shared/scripts/spark_session.py) | Standalone cluster connection, S3A configuration, order schema. |
| [Compute job](../shared/scripts/compute_job.py) | Delivered-order aggregation, report writing and validation. |
| [Storage/compute notebook](../shared/notebooks/02-storage-compute.ipynb) | Read and validate report objects without a running Spark cluster. |

## Quick learning path

From this project directory:

```bash
make demo
```

This starts storage, seeds the dataset, starts Spark with two workers, executes the report job, removes the Spark master and workers, and lists the objects that remain. Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) and run `notebooks/02-storage-compute.ipynb` to verify the report while compute is stopped. Follow the steps below for the interactive experiment.

## Step-by-step walkthrough

### 1. Start and populate persistent storage

```bash
make up
make seed COUNT=20000
make inspect
```

`make up` starts only the S3 and Jupyter services. The generator uploads four CSV order partitions and supporting files to the `raw` bucket. Observe the `orders/part-*.csv` keys and `manifest.json`. The generator prints the manifest as compact JSON; it records the exact number of orders, delivered orders, delivered revenue and daily counts. `make inspect` displays bucket, object size and key in aligned columns. `curated` and `reports` are also available.

### 2. Start a compute cluster

```bash
make compute-up WORKERS=2
```

The master and two Spark workers start, and the command waits until both workers register. Open the [Spark Master UI](http://localhost:8080). Expect two alive workers, four advertised cores and 4 GiB of advertised worker memory in total. These are configured Spark resources, not guaranteed physical CPU or RAM reservations. The data in object storage is unchanged.

### 3. Execute the distributed aggregation

```bash
make run-job
```

The driver reads `s3a://raw/orders/`, validates the input row count, filters `DELIVERED` orders, groups by `restaurant_id`, counts orders and sums `amount_cents`. It writes a headered CSV report to `s3a://reports/restaurant-revenue/`, reads it back and verifies totals. The job displays the ten restaurants with highest revenue and prints:

```text
Compute job OK; report persists independently of the Spark cluster
```

For the default generator (20,000 rows, seed 42), expected totals are:

| Metric | Expected value |
| --- | ---: |
| Input orders | 20,000 |
| Delivered orders | 17,966 |
| Delivered revenue (cents) | 94,534,435 |

If `COUNT` changes, use the generated manifest instead of these constants. Report part filenames and task placement may vary. Each rerun replaces the report at the same prefix.

While the job runs, inspect the Spark Master UI and the application UI at [port 4040](http://localhost:4040) (or 4041 if 4040 is occupied). Look at jobs, stages, tasks, executors, input sizes and shuffle metrics. A small job may finish before the application UI is opened; the master UI remains available until the cluster is stopped.

### 4. Remove compute, retain data

```bash
make compute-down
make inspect
```

The first command stops and removes Spark master and worker containers. The S3 and Jupyter services remain running. The Spark Master UI is no longer available, but `make inspect` still lists source objects and the report under `reports/restaurant-revenue/`.

Open the notebook in JupyterLab and run all cells. It lists report CSV objects, reads them directly via Boto3 and Pandas, displays the top ten restaurants and compares the total orders and revenue with `raw/manifest.json`. The final cell returns `94534435` for the default dataset. No Spark driver or executor is required to read these stored results.

### 5. Recreate compute with another worker count

```bash
make compute-up WORKERS=3
make run-job
make compute-down
make inspect
```

Observe three alive workers in the master UI before running the job. No reseeding is required. The report totals are unchanged, demonstrating that storage and compute can be managed independently. More workers do not necessarily reduce runtime for a small dataset; task parallelism, scheduling overhead and remote I/O matter.

## Graphical interfaces

| Interface | What to inspect |
| --- | --- |
| [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) | Notebook output, report objects and manifest validation, even after compute removal. |
| [Spark Master](http://localhost:8080) | Alive workers, cores, memory, running/completed applications. |
| [Spark application UI](http://localhost:4040) | Jobs, stages, executor metrics and task details while the driver runs. |

Use the terminal command `make inspect` to list persistent objects. The object storage endpoint itself is an API rather than a dashboard.

## Further experiments

- Increase `COUNT` and compare the job with one, two and three workers. Seed once per dataset size; use identical input for each comparison. Record elapsed time and resource usage without assuming linear speedup.
- Compare this architecture with the [Hadoop Cluster and YARN](../hadoop-yarn-cluster/README.md) lab. Discuss local block placement versus network access to an independent storage service.
- Stop compute before reading the report notebook. Explain why this succeeds while the object store must remain available.

## Testing and cleanup

With storage and compute running and a seeded dataset:

```bash
make test
```

The integration check reruns the aggregation and validates both report totals. If compute is stopped, first run `make compute-up`. Finish with:

```bash
make compute-down
make down
```

`make down` stops the whole shared infrastructure, preserving named volumes. Run chapter-level `make reset` only when intentionally deleting shared HDFS and S3 data. Use `make -C .. logs` for troubleshooting.

## References

- [Apache Spark documentation](https://spark.apache.org/docs/3.5.8/)
- [Spark Standalone mode](https://spark.apache.org/docs/3.5.8/spark-standalone.html)
- [Hadoop S3A connector](https://hadoop.apache.org/docs/current/hadoop-aws/tools/hadoop-aws/third_party_stores.html)
