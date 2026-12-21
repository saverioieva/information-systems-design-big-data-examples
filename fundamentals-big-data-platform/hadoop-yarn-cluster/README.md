# Hadoop Cluster and YARN

Part of [Chapter 7 — Big Data Platforms: Fundamentals and Architecture](../README.md). Run all Make commands from this lab directory. The goal is to observe real distributed storage, then execute a real analytical job on the FTGO dataset using Hadoop MapReduce and YARN.

## Quick learning path

| Step | Experiment | Main concept |
| --- | --- | --- |
| A | HDFS files, blocks and replicas | Distributed storage |
| B | Stop and recover a DataNode | Availability |
| C | Seed 20,000 orders and compute delivered revenue | Distributed data-intensive processing |
| D | Inspect completed jobs | Scheduling, locality and shuffle |
| E | Estimate Pi | Compute-intensive processing |

## Architecture

```mermaid
flowchart TD
  C[Hadoop client] -->|Metadata requests| NN[NameNode]
  C -->|Submit application| RM[ResourceManager]
  subgraph W1[Worker 1]
    DN1[DataNode]
    NM1[NodeManager]
    AM[ApplicationMaster]
    NM1 --> AM
  end
  subgraph W2[Worker 2]
    DN2[DataNode]
    NM2[NodeManager]
    T2[Task container]
    NM2 --> T2
  end
  subgraph W3[Worker 3]
    DN3[DataNode]
    NM3[NodeManager]
    T3[Task container]
    NM3 --> T3
  end
  DN1 <-->|Block reports and commands| NN
  DN2 <--> NN
  DN3 <--> NN
  RM <--> NM1
  RM <--> NM2
  RM <--> NM3
  AM <-->|Resource requests and allocations| RM
  AM -->|Launch tasks| NM2
  AM -->|Launch tasks| NM3
  T2 <-->|Block I/O| DN2
  T3 <-->|Block I/O| DN3
  JH[JobHistory Server] -->|Read job history in HDFS| NN
```

The diagram illustrates one possible allocation of an ApplicationMaster and task containers. In the actual cluster, YARN chooses their placement according to available resources and locality preferences. Tasks can access remote DataNodes as well as local ones. Mapper intermediate output is normally stored locally and fetched during shuffle; final output is stored in HDFS.

| Component | Role |
| --- | --- |
| `namenode` | HDFS namespace and block metadata; Hadoop CLI is available in this container. |
| `datanode1`, `datanode2`, `datanode3` | Each worker runs a DataNode and a NodeManager on the same logical host. |
| `resourcemanager` | Cluster-wide YARN resource allocation and application scheduling. |
| `historyserver` | Completed MapReduce job history and counters. |
| `jupyter` | Dataset generation and interactive HDFS and MapReduce notebooks. |

The lab uses one NameNode, a replication factor of **2**, and a 1 MiB block size so block distribution is visible on a small dataset. The three workers are containers on one physical host, not three physical servers. This lab demonstrates DataNode/NodeManager failure, not NameNode high availability. HDFS and YARN security settings are for local learning.

## A. HDFS: inspect real files and blocks

```bash
make hdfs-up
make hdfs-prepare
make hdfs-report
make hdfs-inspect
make notebook
```

Open [NameNode](http://localhost:9870) and browse `/lab/ch7-hdfs-basics/`. Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), then `notebooks/03-hdfs-fundamentals.ipynb`. If Jupyter was already running before this update, restart it using `docker compose -f ../shared/docker-compose.yml --profile notebook restart jupyter` to copy missing notebooks without overwriting existing work.

The preparation target creates `sample.txt` and `blocks.bin` (3.25 MiB). The binary file is deliberately larger than the lab's 1 MiB block size. It has four logical blocks and, with replication 2, eight replicas when healthy. FTGO CSV files are not used to demonstrate splitting because each may fit in one block.

| Observation | Expected value |
| --- | ---: |
| Logical bytes | 3,407,872 |
| Block size | 1,048,576 |
| Logical blocks | 4 |
| Replicated bytes (factor 2) | 6,815,744 |
| Replicated bytes (factor 3) | 10,223,616 |

Inspect actual placement using `make hdfs-inspect` (`hdfs fsck -files -blocks -locations`). The notebook reads real metadata and file bytes using WebHDFS. The last block is partial; accounted replicated bytes exclude additional filesystem/checksum overhead.

```bash
make hdfs-replicate REPLICAS=3
make hdfs-inspect
make hdfs-verify
```

The logical bytes and block IDs remain unchanged; the NameNode coordinates additional replicas. `hdfs-verify` downloads and compares the files byte for byte. The target replication is not necessarily the live replica count during convergence.

### Native HDFS commands

```bash
docker compose -f ../shared/docker-compose.yml --profile hadoop exec namenode bash
export PATH=/opt/hadoop/bin:$PATH
hdfs dfs -ls /lab/ch7-hdfs-basics
hdfs dfs -cat /lab/ch7-hdfs-basics/sample.txt
hdfs dfs -du -v /lab/ch7-hdfs-basics/blocks.bin
hdfs fsck /lab/ch7-hdfs-basics/blocks.bin -files -blocks -locations
exit
```

For a deeper exercise on client-side upload, download, write pipelines and logging, see [HDFS write protocol](HDFS-WRITE-TRACE.md).

## B. DataNode failure and recovery

Use HDFS-only mode, with no active YARN jobs. Open `notebooks/04-hdfs-fault-tolerance.ipynb` and execute the first code cell before stopping a worker.

```bash
make hdfs-fail
make hdfs-report
make hdfs-inspect
make hdfs-verify
```

The target ensures replication 3 before stopping `datanode1`, then waits for two live DataNodes. The binary file should remain readable, although it is under-replicated. Run the notebook's second code cell to compare its SHA-256 hash before and during the outage.

Always recover the worker, even if the exercise fails:

```bash
make hdfs-recover
make hdfs-replicate REPLICAS=2
```

Run the final notebook cell. This demonstrates availability after a DataNode failure, not NameNode high availability. Do not delete volumes to recover a worker.

## C. YARN: process the FTGO orders

```bash
make yarn-up
make status
make seed COUNT=20000
make blocks
make ftgo-revenue
```

`make yarn-up` enables the NodeManagers and starts ResourceManager and JobHistory. `make seed` generates four headered CSV files and uploads them to `/data/ftgo/orders/`, along with the manifest and small text inputs. Each worker advertises 2 vcores and 2048 MB. `make blocks` shows the actual order file placement.

The new job uses Hadoop Streaming, with Python installed in the shared worker image. It runs on YARN, not in Jupyter. The mapper emits `(restaurant_id, amount_cents)` for delivered orders, the combiner may sum local values, shuffle groups by restaurant, and two reducers sum integer cents. Header rows are skipped. The input is the synthetic single-line CSV format produced by the generator.

```mermaid
flowchart LR
  I[FTGO CSV in HDFS] --> M[Python mappers: delivered orders]
  M --> C[Optional local sum]
  C --> S[Shuffle by restaurant]
  S --> R[Two reducers: sum cents]
  R --> O[HDFS revenue output]
```

Output: `/lab/ch7-ftgo-revenue/part-*`. The target replaces only this job's previous output and verifies all restaurant totals against an independent sequential aggregation of the HDFS input and the manifest. Run `make ftgo-verify` to repeat the verification without resubmitting the job. Open `notebooks/05-yarn-mapreduce-ftgo.ipynb` to inspect input, illustrative mapper pairs and the actual reducer output. The sample pairs in the notebook are not captured shuffle files.

Compare this computation with Chapter 8's [Hive](../../big-data-offline-processing/hive-hdfs-warehouse/README.md) and [Spark RDD](../../big-data-offline-processing/spark-rdd-fundamentals/README.md) labs. The equivalent SQL is:

```sql
SELECT restaurant_id, SUM(amount_cents)
FROM orders
WHERE status = 'DELIVERED'
GROUP BY restaurant_id;
```

## D. Monitor real jobs

Open [ResourceManager](http://localhost:8088) and [JobHistory](http://localhost:19888). Select `FTGO-delivered-revenue`, inspect task attempts, locality counters, map output records, combiner counters, shuffle bytes and reducer output records. Use `notebooks/06-mapreduce-monitoring.ipynb` to retrieve actual counters through REST. If the job is not visible yet, wait for history ingestion and retry.

The four input files normally yield at least four map tasks (actual splits determine the count). Map output records equal the number of delivered orders. Reducer output records equal the number of restaurants with delivered orders. Combiner invocation and task placement are not guaranteed. HistoryServer exposes statistics, not the contents of intermediate files.

Optional introductory Word Count:

```bash
make wordcount
```

This reads `/data/ftgo/documents/`, not the order CSV files. Expected counts: `big=2`, `cloud=2`, `data=4`.

## E. Compute-intensive MapReduce: Pi

```bash
make pi MAPPERS=4 POINTS=10000
```

The Hadoop example generates 40,000 quasi-Monte Carlo samples and estimates Pi. No seeded FTGO dataset is needed. Compare with `make pi MAPPERS=2 POINTS=1000` and inspect the completed jobs in HistoryServer. Open `notebooks/07-mapreduce-pi.ipynb` for a local illustration of the estimator and live job history. Local pseudorandom samples are not Hadoop's actual quasi-Monte Carlo points. More samples do not guarantee monotonic improvement.

## Optional: theoretical capacity planning

`notebooks/00-capacity-planning.ipynb` remains a separate sizing exercise. It does not allocate real storage. Use the live notebooks above for actual HDFS experiments.

## Source files

- [Lab Makefile](Makefile), [chapter Makefile](../Makefile), [Compose](../shared/docker-compose.yml)
- [HDFS exercise](../shared/scripts/hdfs_basics.sh), [Hadoop configuration](../shared/conf/)
- [FTGO generator](../shared/scripts/generate.py), [mapper](../shared/scripts/ftgo_mapper.py), [reducer](../shared/scripts/ftgo_reducer.py), [verification and REST client](../shared/scripts/hadoop_observe.py)
- [Worker image](../shared/hadoop/Dockerfile), [notebooks](../shared/notebooks/)

## Testing and cleanup

```bash
make test
make down
```

Run `make seed` before `make test`: it reruns Word Count and FTGO revenue and verifies their results. `make hdfs-demo` runs the non-failure storage experiment; `make demo` runs the YARN jobs including Pi. `make doctor` and `make logs` diagnose the shared infrastructure. `make down` stops Hadoop while preserving volumes; chapter-level `make down` stops Jupyter too. `make hdfs-cleanup` removes only the HDFS demonstration directory. Chapter-level `make reset` deletes all shared volumes, including notebook workspaces: use only for intentional destructive reset.

See [validation notes](../VALIDATION.md) and [Apache Hadoop documentation](https://hadoop.apache.org/docs/r3.5.0/). The first worker build installs Python 3; Docker runtime verification is required on the teaching host.
