# Shared Infrastructure

Common resources for [Hadoop Cluster and YARN](../hadoop-yarn-cluster/README.md), [S3-Compatible Object Storage](../object-storage-fundamentals/README.md) and [Decoupled Storage and Compute](../decoupled-storage-compute/README.md). This directory is not a separate lab.

| Resource | Purpose |
| --- | --- |
| `docker-compose.yml` | Shared Hadoop, SeaweedFS, Python compute and JupyterLab services, profiles and named volumes. |
| `conf/` | Hadoop configuration files. |
| `runtime/` | Shared Python runtime image (JupyterLab, Boto3, Pandas). |
| `scripts/` | Dataset generation, HDFS exercises and DataNode readiness, capacity planning, storage and compute utilities. |
| `notebooks/` | Interactive lab notebooks. |
| `datasets/` | Generated local data (not tracked by Git). |
| `tests/` | Unit tests for shared utilities. |

Use the [chapter Makefile](../Makefile) or the individual lab Makefiles to start services, run exercises and stop the stack. For direct Compose commands from the chapter directory, use `docker compose -f shared/docker-compose.yml` with the appropriate profile. The Compose project name and S3 volume are unchanged; new HDFS volume names end in `_35`. The compute container mounts only the utility source code read-only and obtains all input from S3. JupyterLab mounts this directory at `/workspace`, so its internal notebook, dataset and Python module paths are unchanged.

See the [Chapter 7 guide](../README.md) for the execution order and [validation notes](../VALIDATION.md) for checks still required. From the chapter directory, `make down` preserves the named volumes; `make reset` deletes the shared volumes.
