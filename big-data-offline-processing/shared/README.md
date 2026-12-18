# Shared infrastructure

Common Docker Compose stack, configuration, datasets, runtime images, Hive SQL, scripts and tests for the seven labs. Run shared Make targets here; use the [chapter guide](../README.md) for the learning path. Each lab has its own notebooks and Makefile. Jupyter uses a persistent Docker workspace at `/workspace`, with lab notebooks at `/workspace/<lab-name>/notebooks`. See [validation](VALIDATION.md).


### JupyterLab workspace

Original notebooks are mounted read-only outside the Jupyter root. At startup,
missing notebooks are copied into the `notebook_workspace` Docker volume.
Existing copies are never overwritten, including after a Git pull or restart.
Delete an individual working copy and restart Jupyter to restore that notebook
from the current original. `docker compose down` preserves the workspace;
`down -v` (including the existing `make reset` target) deletes it along with
other project volumes. Export any work you want to keep before resetting.
Scripts and configuration remain read-only; generated datasets retain their
existing shared writable bind mount for HDFS ingestion. Notebook edits and
outputs do not modify the Git-tracked originals.

## Hive on object storage

`make hive-s3-up`, `make hive-s3-seed`, `make hive-s3-setup` and `make smoke-hive-s3` support the [Hive S3 lab](../hive-object-storage/). Hive and YARN worker images include version-matched S3A dependencies; the existing HDFS warehouse remains unchanged.
