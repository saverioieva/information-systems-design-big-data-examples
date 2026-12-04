# Chapter 7 — Fundamentals of a Modern Big Data Platform

Four short, independent Docker demonstrations for the introductory chapter. The purpose is to explain the concepts quickly, not to implement a complete Big Data platform. All examples use technologies already encountered in earlier chapters. No LocalStack, cloud accounts, Hadoop, Hive or Spark are needed in this chapter's labs.

## Classroom learning path

| Demo | Concept | Suggested teaching time | Optional UI |
|---|---|---:|---|
| [MapReduce Fundamentals](mapreduce-fundamentals/README.md) | Map, Shuffle, Reduce | 10 min | 8007, 8086 |
| [Distributed MapReduce](distributed-mapreduce/README.md) | Splitting, parallel workers, aggregation | 10–15 min | 8008, 8087, 15677 |
| [Data Storage Patterns](data-storage-patterns/README.md) | Data Lake, Warehouse, Mart | 10 min | 8088 |
| [Stream Processing Fundamentals](stream-processing-fundamentals/README.md) | Batch vs stream, windowing | 10–15 min | 8009, 8089 |

**Total:** about 40–50 minutes of demonstration and explanation after images are built and services are ready. Initial image pulls, builds and service startup are additional. These are suggested teaching times, not measured runtimes.

## Quick start

Each directory contains `make demo`, which starts the required containers and performs the introductory scenario. For example:

```bash
cd mapreduce-fundamentals
make demo
make down
```

Alternatively, from this chapter's root:

```bash
make demo-mapreduce
make stop-mapreduce
make demo-distributed
make stop-distributed
make demo-storage
make stop-storage
make demo-stream
make stop-stream
```

Start one lab at a time to minimize resource use and avoid port conflicts. Run `make up` in the relevant directory ahead of class to prepare images and services; then run `make demo`. All code runs inside Docker. `make test` in each lab executes its unit tests. The individual READMEs contain **Quick Demo** and **Advanced Experiments (optional)** sections.

## What to emphasize in the slides

- MapReduce is a programming model; the first demo runs in one process.
- Distributed workers can execute independent tasks concurrently; a framework must coordinate their results.
- A lake, warehouse and mart represent different data organization and access patterns; local JSONL and PostgreSQL illustrate the concepts rather than simulate production scale.
- Streaming computes incrementally as events arrive; windowing makes unbounded data manageable.

## Optional experiments

Combining intermediate results, worker failure and retries, skew, idempotency, ETL reconstruction, late events, replay and persistent state remain available in the original implementations. They are **not prerequisites for the introductory classroom demonstrations**. Their code and detailed instructions are retained so students can explore independently.

## HDFS: continue in Chapter 8

The standalone HDFS lab has been removed from this chapter. The real cluster is introduced in [Chapter 8 — Hadoop Cluster and YARN](../big-data-architecture/hadoop-yarn-cluster/README.md). That project already provides block-location inspection (`make blocks` after `make up` and `make seed`), worker failure and recovery, as well as MapReduce on YARN. Use that single infrastructure instead of duplicating a cluster here. The HDFS-only startup target is also available in the Chapter 8 root (`make hdfs-up`).

## Requirements and cleanup

Docker Engine / Docker Desktop with Compose v2, Make, and Internet access for the first image pulls/builds. No host Python or Java installation. All examples use synthetic data, loopback-bound ports and demo credentials; not for production. `make down` preserves volumes; `make reset` **deletes local lab data**. The Data Storage Patterns demo deliberately replaces its previous raw/curated snapshot. Other demos preserve unrelated data (MapReduce replaces the three named samples; distributed and streaming create fresh runs).

If updating an earlier release, replace the previous chapter directory (or remove the obsolete `hdfs-fundamentals` subdirectory) before extracting this archive. Old Docker containers/volumes are not deleted by unzipping. If needed, stop the old HDFS lab with its old `make down` before removing its directory.

See `VALIDATION.md` for checks actually performed and Docker verification instructions.
