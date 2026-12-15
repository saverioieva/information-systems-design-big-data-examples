# Hadoop Cluster and YARN

Part of [Chapter 7 — Big Data Platforms: Fundamentals and Architecture](../README.md). Run commands from this lab directory unless otherwise indicated.

Explore the execution of a distributed MapReduce job on a local Hadoop 3 cluster. HDFS persists and replicates input blocks, YARN allocates resources and launches application processes, and MapReduce performs the computation. The JobHistory Server exposes information about completed jobs.

## Learning goals

- Inspect the HDFS namespace, block locations and replication.
- Distinguish NameNode, DataNode, ResourceManager, NodeManager and ApplicationMaster responsibilities.
- Submit Word Count and numerical estimation jobs, and inspect task counters and resource usage.
- Relate block placement to map-task data locality and observe worker failure and recovery.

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
| `jupyter` | Dataset generation and interactive capacity-planning notebook. |

The lab uses one NameNode, a replication factor of **2**, and a 1 MiB block size so block distribution is visible on a small dataset. The three workers are containers on one physical host, not three physical servers. This lab demonstrates DataNode/NodeManager failure, not NameNode high availability. HDFS and YARN security settings are for local learning.

## Source code and configuration

| File | Purpose |
| --- | --- |
| [Makefile](Makefile) | Commands for this lab, delegating to the chapter Makefile. |
| [Shared Compose file](../shared/docker-compose.yml) | Services, ports, volumes and profiles. |
| [core-site.xml](../shared/conf/core-site.xml) | Default HDFS endpoint. |
| [hdfs-site.xml](../shared/conf/hdfs-site.xml) | Storage directories, block size, replication. |
| [yarn-site.xml](../shared/conf/yarn-site.xml) | ResourceManager, NodeManager resources and shuffle service. |
| [mapred-site.xml](../shared/conf/mapred-site.xml) | MapReduce framework and memory settings, job history. |
| [Worker entrypoint](../shared/scripts/hadoop_worker.sh) | Starts both worker daemons and manages their lifecycle. |
| [Dataset generator](../shared/scripts/generate.py) | Reproducible CSV and Word Count inputs. |
| [Capacity planning notebook](../shared/notebooks/00-capacity-planning.ipynb) | Storage and node-count calculations. |

## Quick learning path

Run commands from this project directory:

```bash
make demo
```

This starts Hadoop, generates and uploads the dataset, runs Word Count and Pi, and displays the application and block status. Follow the walkthrough below to execute the phases individually. Open the NameNode, ResourceManager and JobHistory interfaces once services are ready.

## Step-by-step walkthrough

### 1. Start the cluster and inspect resources

```bash
make up
make status
```

`make up` waits for three live DataNodes, exits HDFS safe mode when ready, waits for three running NodeManagers and starts the JobHistory Server. `make status` lists YARN nodes and applications using the native Hadoop CLI output. The shared dataset generator prints the manifest as compact JSON, including the daily breakdown. Observe the three `RUNNING` NodeManagers. Each advertises 2 vcores and 2048 MB of memory, as configured in `yarn-site.xml`.

### 2. Generate and upload data

```bash
make seed COUNT=20000
make blocks
```

The generator creates four CSV order partitions, a restaurant table, a document and a log, then uploads them to `/data/ftgo/`. `make blocks` uses `hdfs fsck` to display the order files, block IDs, replication and block locations. Expect two replicas per block when the cluster is healthy. Block IDs and exact placement vary.

Inspect the input document from the Hadoop CLI:

```bash
cd ..
docker compose -f shared/docker-compose.yml --profile hadoop exec -T namenode /opt/hadoop/bin/hdfs dfs -cat /data/ftgo/documents/documents.txt
cd hadoop-yarn-cluster
```

Expected content:

```text
big data big
data cloud
cloud data data
```

### 3. Run distributed Word Count

```bash
make wordcount
```

The Hadoop example JAR submits a MapReduce application to YARN. An ApplicationMaster requests task resources, NodeManagers launch task processes and reducers aggregate counts. The command displays the final HDFS output:

```text
big     2
cloud   2
data    4
```

Open JobHistory, select the completed Word Count job and examine map/reduce attempts, elapsed time, input/output records and shuffle counters. Where available, inspect `DATA_LOCAL_MAPS`, `RACK_LOCAL_MAPS` and `OTHER_LOCAL_MAPS`. Even a small input uses the distributed framework, although it may need only one map task. Compare these responsibilities with the [Distributed MapReduce](../distributed-mapreduce/README.md) lab, where coordination is implemented at application level.

### 4. Run Pi estimation

```bash
make pi MAPPERS=4 POINTS=10000
```

The Hadoop example uses a deterministic quasi-Monte Carlo sequence to sample points in a unit square and estimates Pi from the ratio of points inside a quarter circle. The first argument selects the number of map tasks; the second controls samples per mapper. Here the total is 40,000 samples. The printed estimate should be near Pi; it is not an exact result. Compare with `make pi MAPPERS=2 POINTS=1000` and observe task counts, elapsed time and estimates in JobHistory. More samples do not guarantee monotonic improvement in every run.

### 5. Explore capacity planning

```bash
make notebook
```

Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), then run `notebooks/00-capacity-planning.ipynb`. The example uses 400 TB raw data, retained compression fraction 0.6, replication 3, 10% annual growth, a three-year horizon, 25% temporary-space allowance and 20% reserve. It computes 1,597.2 TB and 40 nodes with 40 TB usable capacity each. At year zero, the model requires 30 nodes. This is a storage-capacity estimate, not a complete hardware sizing model.

## Graphical interfaces

| Interface | What to inspect |
| --- | --- |
| [HDFS NameNode](http://localhost:9870) | Overview, capacity, live/dead DataNodes, file browser (`/data/ftgo/` and `/lab/ch7-wordcount/`). |
| [YARN ResourceManager](http://localhost:8088) | Applications, scheduler, node list, allocated resources and application states. |
| [MapReduce JobHistory](http://localhost:19888) | Completed jobs, maps/reduces, task attempts, counters, diagnostics. |
| [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) | Run capacity-planning notebook. |

Some internal container-host links may not resolve in the host browser. Use the exposed overview pages and the CLI for detailed diagnostics.

## Further experiments

### Worker failure and recovery

Run a longer job in one terminal:

```bash
make pi MAPPERS=12 POINTS=1000000
```

While it is active, use a second terminal in this project directory:

```bash
make fail
make status
make blocks
make recover
make status
```

`make fail` stops worker 1 (both DataNode and NodeManager). Node liveness changes after failure-detection timeouts. Depending on placement and timing, tasks may retry, fail or finish before the stop. With healthy replicas, HDFS can re-replicate blocks. `make recover` starts the worker and waits for three registered NodeManagers and DataNodes. Observe changes in both web interfaces; do not assume every run exhibits a retry.

### Resource allocation

Compare the resource definitions in `yarn-site.xml` with the container requests in `mapred-site.xml`. Change settings only with the cluster stopped, then recreate the relevant containers and rerun a job. Discuss why requests exceeding available resources can remain queued or be rejected. To inspect application logs, run from this directory (replace the ID with the real application ID):

```bash
make -C .. job-logs APP_ID=application_1234567890000_0001
```

## Testing and cleanup

```bash
make test
make down
```

`make test` reruns Word Count and compares the actual HDFS output with the expected counts. `make down` stops Hadoop services and preserves named volumes. From the chapter directory, `make down` stops the entire shared infrastructure, including JupyterLab. `make reset` at chapter level deletes shared HDFS and S3 volumes; use it only when you intend to discard their data. Inspect service logs using `make -C .. logs`.

## References

- [Apache Hadoop documentation](https://hadoop.apache.org/docs/r3.5.0/)
- [HDFS architecture](https://hadoop.apache.org/docs/current/hadoop-project-dist/hadoop-hdfs/HdfsDesign.html)
- [YARN architecture](https://hadoop.apache.org/docs/current/hadoop-yarn/hadoop-yarn-site/YARN.html)

The cluster uses Hadoop 3.5.0 (Java 17). A fresh HDFS volume is used for this version; seed the dataset again after the update.

See [chapter validation notes](../VALIDATION.md) for completed static/unit checks and integration checks still required on a Docker host.
