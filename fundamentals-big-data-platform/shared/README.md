# Shared Infrastructure

Common resources for [Hadoop Cluster and YARN](../hadoop-yarn-cluster/README.md), [S3-Compatible Object Storage](../object-storage-fundamentals/README.md) and [Decoupled Storage and Compute](../decoupled-storage-compute/README.md). This directory is not a separate lab.

| Resource | Purpose |
| --- | --- |
| `docker-compose.yml` | Shared Hadoop, SeaweedFS, Spark and JupyterLab services, profiles and named volumes. |
| `conf/` | Hadoop configuration files. |
| `runtime/` | Shared Python, Java and Spark runtime image. |
| `scripts/` | Dataset generation, capacity planning, storage and compute utilities. |
| `notebooks/` | Interactive lab notebooks. |
| `datasets/` | Generated local data (not tracked by Git). |
| `tests/` | Unit tests for shared utilities. |

Use the [chapter Makefile](../Makefile) or the individual lab Makefiles to start services, run exercises and stop the stack. For direct Compose commands from the chapter directory, use `docker compose -f shared/docker-compose.yml` with the appropriate profile. The Compose project name and named volumes are unchanged. JupyterLab mounts this directory at `/workspace`, so its internal notebook, dataset and Python module paths are unchanged.
