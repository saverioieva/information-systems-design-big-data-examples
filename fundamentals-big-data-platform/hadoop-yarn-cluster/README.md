# Hadoop Cluster and YARN

Part of [Chapter 7 — Big Data Platforms: Fundamentals and Architecture](../README.md). Run commands from this lab directory unless otherwise indicated.

Explore HDFS independently of YARN, then execute distributed MapReduce jobs on the same local Hadoop 3 cluster. HDFS persists and replicates input blocks, YARN allocates resources and launches application processes, and MapReduce performs the computation. The JobHistory Server exposes information about completed jobs.

## Learning goals

- Use native HDFS commands to upload, read, download and inspect files.
- Compare logical file size, block size, replica locations and storage overhead.
- Read a replicated file with a DataNode stopped and verify its content after recovery.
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
| [HDFS exercise script](../shared/scripts/hdfs_basics.sh) | Deterministic test files, native CLI operations, replication and byte-for-byte verification. |
| [DataNode readiness script](../shared/scripts/wait_hdfs.sh) | Waits for the NameNode to report the expected live DataNodes. |
| [Worker entrypoint](../shared/scripts/hadoop_worker.sh) | Starts both worker daemons and manages their lifecycle. |
| [Dataset generator](../shared/scripts/generate.py) | Reproducible CSV and Word Count inputs. |
| [Capacity planning notebook](../shared/notebooks/00-capacity-planning.ipynb) | Storage and node-count calculations. |

## Quick learning path

Run commands from this lab directory. Follow **Part A (HDFS Fundamentals)** during the filesystem lectures, and **Part B (YARN and MapReduce)** after introducing the execution architecture. They use the same persistent HDFS volumes; there is no second cluster.

```bash
make hdfs-up
make hdfs-prepare
make hdfs-report
make hdfs-inspect
make hdfs-replicate REPLICAS=3
make hdfs-verify
```

Optional: follow the DataNode failure exercise in Part A, then recover the worker before moving on. For the execution lectures:

```bash
make yarn-up
make seed COUNT=20000
make blocks
make wordcount
make pi MAPPERS=4 POINTS=10000
```

`make hdfs-demo` runs the HDFS preparation, inspection, replication change and verification without a failure injection, ending with replication factor 2. `make demo` remains the original YARN/MapReduce scenario. To switch from a running YARN cluster to HDFS-only mode, first finish all jobs: `make hdfs-up` stops the ResourceManager and JobHistory Server and configures the workers to run only DataNodes.

## Part A — HDFS Fundamentals

### A1. Start HDFS without YARN

```bash
make hdfs-up
make hdfs-report
```

Only the NameNode and three DataNodes are needed. Neither YARN nor JupyterLab is started by this target. It waits for three live DataNodes and for HDFS to leave safe mode automatically. Open the [NameNode Web UI](http://localhost:9870) and inspect the Overview and Datanodes sections. A live DataNode is one the NameNode considers available, not simply a running container.

### A2. Use the native HDFS shell

Open a shell in the NameNode container (the Hadoop client is installed there). From the **lab directory**, run:

```bash
docker compose -f ../shared/docker-compose.yml --profile hadoop exec namenode bash
```

The following commands run **inside the container**. The client uses `fs.defaultFS=hdfs://namenode:8020` from `core-site.xml`. The local temporary directory is not HDFS; paths passed to `hdfs dfs` are HDFS paths unless explicitly qualified otherwise.

```bash
export PATH=/opt/hadoop/bin:$PATH
work=$(mktemp -d)
printf 'big data big\ndata cloud\ncloud data data\n' > "$work/input.txt"
hdfs dfs -mkdir -p /lab/ch7-hdfs-basics/manual
hdfs dfs -put -f "$work/input.txt" /lab/ch7-hdfs-basics/manual/input.txt
hdfs dfs -ls /lab/ch7-hdfs-basics/manual
hdfs dfs -cat /lab/ch7-hdfs-basics/manual/input.txt
hdfs dfs -get /lab/ch7-hdfs-basics/manual/input.txt "$work/download.txt"
cmp "$work/input.txt" "$work/download.txt" && echo 'Identical bytes'
hdfs dfs -du -v /lab/ch7-hdfs-basics/manual/input.txt
hdfs dfs -rm /lab/ch7-hdfs-basics/manual/input.txt
hdfs dfs -rmdir /lab/ch7-hdfs-basics/manual
rm -rf "$work"
exit
```

| Command | Concept to observe |
| --- | --- |
| `-mkdir`, `-ls` | Distributed filesystem namespace, managed by the NameNode. |
| `-put` | Client uploads local bytes to HDFS; the NameNode returns block placement, and DataNodes store replicas. |
| `-cat`, `-get` | Client obtains block locations from the NameNode and reads block data from DataNodes. |
| `-du` | Logical bytes and accounted replicated space. |
| `-rm`, `-rmdir` | Remove the demonstration file and empty directory. |

The client is colocated with the NameNode in this lab, but the client and the NameNode are logically distinct processes. File bytes do not pass through the NameNode daemon. In the NameNode UI, use **Utilities → Browse the file system** (or the filesystem browser) before removing the file. Some links to container hostnames may not resolve in the host browser; the native CLI is authoritative for block locations.

#### Observe the HDFS write protocol

Open a new shell in the NameNode container from the lab directory:

```bash
docker compose -f ../shared/docker-compose.yml --profile hadoop exec namenode bash
```

Run all the following commands in the same container shell. Create a fresh temporary directory and a 3 MiB test file:

```bash
export PATH=/opt/hadoop/bin:$PATH
work=$(mktemp -d)
dd if=/dev/zero of="$work/trace.bin" bs=1M count=3
hdfs dfs -mkdir -p /lab/ch7-hdfs-basics/manual
```

**Enable client logging.** The lab mounts its Hadoop configuration at `/conf` in read-only mode. Copy the active configuration and the original Hadoop logging configuration into a temporary directory. This preserves the cluster settings without changing the running services.

```bash
mkdir -p "$work/conf"
cp -a "$HADOOP_CONF_DIR/." "$work/conf/"
cp /opt/hadoop/etc/hadoop/log4j.properties "$work/conf/"

cat >> "$work/conf/log4j.properties" <<'EOF'

log4j.logger.org.apache.hadoop.hdfs.DataStreamer=TRACE
log4j.logger.org.apache.hadoop.hdfs.DFSOutputStream=TRACE
log4j.logger.org.apache.hadoop.hdfs.DFSClient=DEBUG
EOF
```

**Upload the file.** Use 1 MiB blocks and replication factor 2. Save the detailed client log instead of printing every packet event to the terminal. The temporary configuration applies only to this command.

```bash
HADOOP_CONF_DIR="$work/conf" \
HADOOP_ROOT_LOGGER=INFO,console \
hdfs dfs \
    -Ddfs.blocksize=1048576 -Ddfs.replication=2 \
    -put -f "$work/trace.bin" /lab/ch7-hdfs-basics/manual/trace.bin \
    > "$work/hdfs-write.log" 2>&1
```

Check the exit status immediately (`echo $?` should print `0`). If the upload fails, inspect the log with `cat "$work/hdfs-write.log"` before continuing.

**1. Observe block allocation and pipeline setup.**

```bash
grep -E 'Allocating new block|pipeline =|Closing old block' \
    "$work/hdfs-write.log"
```

For each block, identify the allocation request, the ordered list of DataNodes in the write pipeline, the block ID and the closing event. The pipeline can differ between blocks of the same file.

**2. Observe packet acknowledgements.**

```bash
grep 'reply: SUCCESS' "$work/hdfs-write.log" | head -n 5
```

The `seqno` identifies the packet. Two `reply: SUCCESS` entries in one acknowledgement indicate successful responses from both DataNodes in the pipeline. These are HDFS application-level acknowledgements, not TCP ACKs. Blocks are transferred in packets containing data and checksums, which explains the large number of messages in the full log.

The client requests block locations from the NameNode and sends packets to the first DataNode. That DataNode forwards packets to the next replica, and acknowledgements travel back along the pipeline. File bytes do not pass through the NameNode daemon.

**3. Verify final block placement.**

```bash
HADOOP_CONF_DIR="$work/conf" \
hdfs fsck /lab/ch7-hdfs-basics/manual/trace.bin -files -blocks -locations
```

Expect three logical blocks and six replicas in a healthy cluster. Compare the block IDs and DataNode locations with the client log. Inspect `trace.bin` in the [NameNode filesystem browser](http://localhost:9870/explorer.html#/lab/ch7-hdfs-basics/manual). The browser and `fsck` show final metadata, not a live packet trace.

Optionally, in a second terminal on the host, from the lab directory, follow the DataNode logs while repeating the upload:

```bash
docker compose -f ../shared/docker-compose.yml --profile hadoop \
    logs -f datanode1 datanode2 datanode3
```

Stop following the logs with Ctrl+C. Default worker logging may show block-level events rather than individual packets.

When finished, remove the demonstration file and temporary local directory:

```bash
hdfs dfs -rm /lab/ch7-hdfs-basics/manual/trace.bin
hdfs dfs -rmdir /lab/ch7-hdfs-basics/manual
rm -rf "${work:?}"
exit
```

### A3. Make block splitting and placement visible

From the lab directory (after exiting the container shell):

```bash
make hdfs-prepare
make hdfs-inspect
```

The script creates two reproducible files in `/lab/ch7-hdfs-basics/` independently of FTGO and the notebook: `sample.txt` and `blocks.bin`. It overwrites only those two demonstration files. The binary file is exactly **3,407,872 bytes (3.25 MiB)**, with distinct markers at each logical block boundary. It is uploaded with a 1 MiB block size and replication factor 2. The script waits for two replicas per block and verifies the downloaded content.

```mermaid
flowchart LR
  F[blocks.bin: 3.25 MiB] --> B0[Block 0: 1 MiB]
  F --> B1[Block 1: 1 MiB]
  F --> B2[Block 2: 1 MiB]
  F --> B3[Block 3: 0.25 MiB]
```

This is the logical split, not a prediction of which DataNode receives which block. For actual placement, use the `fsck` output. The inspection target runs these native commands inside the NameNode container:

```bash
hdfs dfs -ls /lab/ch7-hdfs-basics
hdfs dfs -stat 'bytes=%b block_size=%o target_replication=%r' /lab/ch7-hdfs-basics/blocks.bin
hdfs dfs -du -v /lab/ch7-hdfs-basics/blocks.bin
hdfs fsck /lab/ch7-hdfs-basics/blocks.bin -files -blocks -locations
```

Expected observations in a healthy cluster:

| Quantity | Expected value |
| --- | ---: |
| Logical file size | 3,407,872 bytes |
| Configured block size | 1,048,576 bytes |
| Logical blocks | 4 (3 full, 1 partial) |
| Target replicas per block | 2 |
| Total block replicas | 8 |
| Replicated space accounted by `du` | 6,815,744 bytes |

Read the block IDs, lengths, number of live replicas and locations from `fsck`. The IDs and placement can vary. Replicas of a block are stored on different DataNodes; the lab does not simulate independent physical failure domains or multiple racks. The last block uses only its actual length, not an entire 1 MiB of padding. The `du` value is not a measurement of total DataNode disk overhead (e.g., checksum metadata).

### A4. Change replication without changing the file

#### Default replication versus per-file replication

The `dfs.replication` property in `hdfs-site.xml` specifies the default replication factor for newly created replicated files. In this lab the default is 2, even though three DataNodes are available. Changing the default does not retroactively change existing files. A client can override it at creation time with `-Ddfs.replication=3` before `-put`.

The NameNode stores the desired replication factor in each file's metadata. Different files can therefore have different replication factors. To change an existing file, use `hdfs dfs -setrep` rather than uploading it again.

**Manual experiment (optional).** In the NameNode container shell, after the write-protocol experiment in A2, inspect `trace.bin` and change its replication factor. Ensure all three DataNodes are live before using `-w`, which waits for replication to converge.

```bash
hdfs getconf -confKey dfs.replication
hdfs dfs -stat 'target_replication=%r' /lab/ch7-hdfs-basics/manual/trace.bin
hdfs fsck /lab/ch7-hdfs-basics/manual/trace.bin -files -blocks -locations

hdfs dfs -setrep -w 3 /lab/ch7-hdfs-basics/manual/trace.bin
hdfs fsck /lab/ch7-hdfs-basics/manual/trace.bin -files -blocks -locations
```

Compare the block IDs and locations before and after the change. The three logical blocks remain unchanged, while the number of live replicas increases from six to nine after convergence. The client does not resend the file: the NameNode schedules replication between DataNodes. During the original upload, by contrast, the client establishes the write pipeline.

Restore the original replication factor:

```bash
hdfs dfs -setrep -w 2 /lab/ch7-hdfs-basics/manual/trace.bin
hdfs fsck /lab/ch7-hdfs-basics/manual/trace.bin -files -blocks -locations
```

The NameNode schedules removal of excess replicas. The logical file content and block IDs remain unchanged. Exit the container shell before running the Make targets below.

#### Automated experiment

```bash
make hdfs-replicate REPLICAS=3
make hdfs-verify
```

The target runs `hdfs dfs -setrep -w 3 /lab/ch7-hdfs-basics/blocks.bin`, then prints the file metadata, `du` and `fsck`. The `-w` flag waits for the requested replication, bounded by a timeout in this lab. Do this with all three DataNodes live.

| Property of `blocks.bin` | Replication 2 | Replication 3 |
| --- | ---: | ---: |
| Logical bytes | 3,407,872 | 3,407,872 |
| Logical blocks | 4 | 4 |
| Block replicas after convergence | 8 | 12 |
| Accounted replicated bytes | 6,815,744 | 10,223,616 |

`make hdfs-verify` downloads the binary file to a temporary directory, compares it byte for byte with the deterministic original, and also checks the text file. Replication changes redundancy, not the logical content or block count. Only the binary file's replication is changed; the text file retains factor 2. `-stat` reports the desired replication factor, whereas `fsck` reports observed block locations and live replicas. Do not equate the two while replication is in progress.

### A5. Stop one DataNode, read the data, recover

Optional failure experiment: use the **HDFS-only mode** and do not run it during a YARN job. First complete A3. The failure target ensures three replicas of the binary file before stopping worker 1.

```bash
make hdfs-fail
make hdfs-report
make hdfs-inspect
make hdfs-verify
```

`make hdfs-fail` stops `datanode1` and waits (up to five minutes) for the NameNode to report two live DataNodes. If detection times out, inspect `make hdfs-report` and recover the stopped worker before continuing. The binary file should remain readable with two live replicas per block, even though its target replication is still 3. The `fsck` report can show under-replication without missing blocks; the read comparison distinguishes availability from full redundancy. The NameNode cannot place a third distinct replica on only two live DataNodes. A running cluster may also re-replicate other files with target replication 2.

Restore the stopped worker:

```bash
make hdfs-recover
make hdfs-report
make hdfs-inspect
make hdfs-replicate REPLICAS=2
```

Recovery starts the same container, waits for three registered live DataNodes, waits for replication 3 of the binary file and verifies the bytes again. Finally, restore replication 2 if desired. Recovery may reuse the replicas on the returning worker; it does not necessarily require copying new blocks. The experiment demonstrates DataNode failure tolerance, not NameNode failover or disaster recovery. All containers share one physical host.

### A6. Finish the HDFS exercise

```bash
make hdfs-cleanup
make hdfs-down
```

`hdfs-cleanup` removes only `/lab/ch7-hdfs-basics/`, including any manual exercise files there. `hdfs-down` stops Hadoop services without deleting named volumes. If continuing immediately to Part B, cleanup and shutdown are optional: `make yarn-up` enables the NodeManagers, starts the ResourceManager and JobHistory Server, and reuses the same HDFS data. No formatting is required. Do not call `make hdfs-up` while YARN jobs are active.

## Part B — YARN and MapReduce

### 1. Start the cluster and inspect resources

```bash
make yarn-up
make status
```

`make yarn-up` (alias of `make up`) waits for three live DataNodes, waits for HDFS to leave safe mode automatically, waits for three running NodeManagers and starts the JobHistory Server. `make status` lists YARN nodes and applications using the native Hadoop CLI output. The shared dataset generator prints the manifest as compact JSON, including the daily breakdown. Observe the three `RUNNING` NodeManagers. Each advertises 2 vcores and 2048 MB of memory, as configured in `yarn-site.xml`.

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
| [HDFS NameNode](http://localhost:9870) | Overview, capacity, live/dead DataNodes, file browser (`/lab/ch7-hdfs-basics/`, `/data/ftgo/` and `/lab/ch7-wordcount/`). |
| [YARN ResourceManager](http://localhost:8088) | Applications, scheduler, node list, allocated resources and application states. |
| [MapReduce JobHistory](http://localhost:19888) | Completed jobs, maps/reduces, task attempts, counters, diagnostics. |
| [JupyterLab](http://localhost:8888/lab?token=bigdata-lab) | Run capacity-planning notebook. |

Some internal container-host links may not resolve in the host browser. Use the exposed overview pages and the CLI for detailed diagnostics.

## Further experiments

### Worker failure and recovery during YARN execution

This is distinct from the HDFS-only experiment in Part A; start the full cluster first. Run a longer job in one terminal:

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

For Part A, `make hdfs-verify` checks the prepared HDFS files without launching YARN; use `make hdfs-demo` to prepare them and exercise replication from scratch. For Part B, `make test` reruns Word Count and compares the actual HDFS output with the expected counts. `make down` stops Hadoop services and preserves named volumes. From the chapter directory, `make down` stops the entire shared infrastructure, including JupyterLab. `make reset` at chapter level deletes shared HDFS and S3 volumes; use it only when you intend to discard their data. Inspect service logs using `make -C .. logs`.

## References

- [Apache Hadoop documentation](https://hadoop.apache.org/docs/r3.5.0/)
- [Hadoop 3.5.0 File System Shell](https://hadoop.apache.org/docs/r3.5.0/hadoop-project-dist/hadoop-common/FileSystemShell.html)
- [HDFS Commands Guide](https://hadoop.apache.org/docs/r3.5.0/hadoop-project-dist/hadoop-hdfs/HDFSCommands.html)
- [HDFS architecture](https://hadoop.apache.org/docs/current/hadoop-project-dist/hadoop-hdfs/HdfsDesign.html)
- [YARN architecture](https://hadoop.apache.org/docs/current/hadoop-yarn/hadoop-yarn-site/YARN.html)

The cluster uses Hadoop 3.5.0 (Java 17). A fresh HDFS volume is used for this version; seed the dataset again after the update.

See [chapter validation notes](../VALIDATION.md) for completed static/unit checks and integration checks still required on a Docker host.
