# Big Data Platforms: Fundamentals and Architecture

Hands-on examples for Chapter 7 (A.Y. 2026/27) of **Information Systems Design and Big Data**. The seven laboratories connect data processing models and analytical storage patterns to distributed infrastructure. Begin with small Python-based examples, then explore Hadoop, S3-compatible storage, and independent compute containers using reproducible datasets.

## Projects

| Project | What you will learn | Main technologies |
| --- | --- | --- |
| [MapReduce Fundamentals](mapreduce-fundamentals/README.md) | Implement Word Count through Map, Shuffle and Reduce; inspect intermediate key-value pairs and the effect of a combiner; benchmark sequential and local multicore execution with and without persistent stage storage. | Python, FastAPI, MongoDB |
| [Distributed MapReduce](distributed-mapreduce/README.md) | Execute map tasks on multiple workers, use Kafka for key-partitioned Shuffle, coordinate batch completion, benchmark scalability and observe replay. | FastAPI, Kafka, MongoDB, Python workers, Kafbat UI |
| [Data Storage Patterns](data-storage-patterns/README.md) | Ingest raw JSONL into an S3 data lake; load a common star schema into row- and column-oriented warehouses, query two data marts, compare native OLAP operations on 20,000 synthetic orders, compare direct star-schema joins with a view and inspect EXPLAIN, and explore FTGO warehouse and data mart dashboards. | SeaweedFS, S3, JSONL, Python ETL, PostgreSQL, ClickHouse, Adminer, Apache Superset |
| [Stream Processing Fundamentals](stream-processing-fundamentals/README.md) | Compare batch and incremental aggregation; explore event time, tumbling, sliding and count windows. | Kafka, Python, PostgreSQL, FastAPI, Kafbat UI |
| [Hadoop Cluster and YARN](hadoop-yarn-cluster/README.md) | First use native HDFS commands, inspect four deterministic blocks, vary replication and verify reads during a DataNode failure; then aggregate delivered FTGO revenue through YARN and inspect real job counters. | Hadoop, HDFS, YARN, JobHistory Server, JupyterLab |
| [S3-Compatible Object Storage](object-storage-fundamentals/README.md) | Create buckets, manipulate objects, inspect metadata and prefixes, and generate presigned URLs. | SeaweedFS, S3 API, Boto3, JupyterLab |
| [Decoupled Storage and Compute](decoupled-storage-compute/README.md) | Execute an analytical job in a disposable Python container and verify that input and output persist in object storage. | Python, Boto3, SeaweedFS, JupyterLab |

## Requirements

- Docker Engine or Docker Desktop with Docker Compose v2.
- GNU Make and a terminal (Windows users can use WSL with Docker integration).
- Internet access for the first image pulls and builds.
- For the infrastructure labs, allow at least 15 GB of disk space and preferably 8–12 GB of Docker RAM. Run one stack at a time. Hadoop containers use `linux/amd64`; ARM hosts may need emulation.

Python, Hadoop (Java 17) and JupyterLab run inside containers. The notebook environment uses standard Python and Boto3 for capacity planning and S3 experiments. No additional distributed analytics runtime is required for these notebooks; the higher-level analytics APIs are covered in [Chapter 8](../big-data-offline-processing/README.md). Services bind to localhost and use demonstration credentials; they are intended for local exercises, not production deployments.

## Getting started

Choose a project and follow its README. Each guide explains the architecture, data flow, commands, interfaces, expected results and further experiments. For example, from this chapter directory:

```bash
cd mapreduce-fundamentals
make demo
make down
```

All seven projects provide `make demo` for an introductory scenario. In MapReduce Fundamentals, `make demo-sequential` and `make demo-parallel` illustrate local execution; `make benchmark` (in memory), `make benchmark-persistent` (MongoDB-backed stages), and `make benchmark-compare` compare the same reproducible synthetic text with sequential execution and pools of 2, 4 and 8 processes. Distributed MapReduce also provides `make benchmark` with the same synthetic workload, comparing 1, 2, 4 and 8 mapper/reducer workers per role. The first run may require substantial image downloads. The infrastructure labs also offer Jupyter notebooks for interactive exploration. Run `make down` in the project directory when finished. For the Hadoop lab, this stops only Hadoop services; run `make -C .. down` from that lab to stop the entire shared stack, including JupyterLab. To stop every stack from the chapter directory, use `make stop-all`.

In Data Storage Patterns, `make up` starts the complete stack including Superset without replacing the snapshot. `make demo` runs the full 20,000-order lake-to-BI workflow and prints the dashboard URLs; `make demo-small` retains the six-order walkthrough, and `make up-core` starts only the SQL/storage services. See the [quick demo](data-storage-patterns/README.md#quick-demo-10-minutes).

The Hadoop lab has two separate learning paths using the same volumes. From `hadoop-yarn-cluster/`, use `make hdfs-up` and `make hdfs-prepare` for filesystem operations, or `make hdfs-demo` for the non-failure HDFS sequence. The optional `make hdfs-fail` / `make hdfs-recover` experiment demonstrates replicated reads during a DataNode outage. Finish and recover before `make yarn-up`, which enables YARN for the MapReduce section. After `make yarn-up`, run `make seed COUNT=20000` and `make ftgo-revenue` to use the generated orders in a real Hadoop Streaming job. Live HDFS, failure, FTGO, monitoring and Pi notebooks complement the CLI exercises. See the [Hadoop lab guide](hadoop-yarn-cluster/README.md#quick-learning-path).

## Infrastructure and shared datasets

The first four projects have independent Compose stacks. The three infrastructure projects share the [shared infrastructure](shared/README.md), located under `shared/`. It contains the Compose file, Hadoop configuration, runtime image, utility scripts, notebooks, generated datasets and infrastructure tests. The chapter Makefile and each lab Makefile remain the entry points; run the documented commands from the same directories as before. They use Compose profiles (`hadoop`, `s3`, `compute`, `notebook`) to start only the required services. This allows object data to persist while compute is stopped and recreated.

The shared generator creates synthetic FTGO orders in four CSV files, restaurant metadata, a Word Count document, logs and a JSON manifest with exact order counts and delivered revenue. Currency values are integer cents. The default generation uses 20,000 orders and seed 42. The manifest is the reference for validating the analytical report. The terminal generator output shows the same manifest in compact JSON, including daily counts.

The shared infrastructure uses Compose project `bigdata-course`. Other course examples using that same project and volumes must not run simultaneously. Stop the shared stack with chapter-level `make down` before switching to them. Hadoop servers use the official `apache/hadoop:3.5.0` image. The HDFS volume names have a `_35` suffix to initialize a fresh cluster without silently upgrading previous HDFS volumes; the S3 volume is unchanged. Before replacing the old directory, stop its stack using its original Makefile. Regenerate the synthetic HDFS dataset after updating. Named volumes retain data across shutdowns; `make reset` at chapter level deletes the shared HDFS and S3 volumes. It does not reset the four independent projects.

## Testing

From the chapter directory, `make test` executes the pure Python unit tests for the four introductory projects and the shared data-generation/capacity-planning utilities. Each project's README also provides integration checks against its running services. Use `make smoke-all` for the shared infrastructure's end-to-end sequence, starting with Hadoop and then S3 and Python compute. Stop other stacks before running it. See [VALIDATION.md](VALIDATION.md) for completed and pending checks. The [Chapter 8 labs](../big-data-offline-processing/README.md) have their own stack; stop this chapter with `make stop-all` before switching.
