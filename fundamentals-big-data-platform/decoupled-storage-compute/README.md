# Decoupled Storage and Compute

Part of [Chapter 7 — Big Data Platforms: Fundamentals and Architecture](../README.md). Run commands from this lab directory unless otherwise indicated.

A disposable Python container reads FTGO orders from persistent S3-compatible storage, aggregates delivered-order revenue by restaurant and writes a CSV report to the same storage service. Removing and recreating compute does not remove stored data.

## Learning goals

- Distinguish the lifecycle of storage from that of compute resources.
- Read input and write output through an object-storage API, without a shared local dataset directory.
- Verify the result against the generated manifest before and after removing compute.

## Architecture

```mermaid
flowchart LR
  J[JupyterLab / Python client] <-->|S3 API: seed and inspect| S[SeaweedFS S3]
  C[Disposable Python compute container] <-->|S3 API: GET and PUT| S
  S --> V[(Persistent volume: raw, curated, reports)]
```

| Component | Role |
| --- | --- |
| `seaweedfs` | Stores input CSV objects, manifest and output report in a persistent named volume. |
| `compute` | Runs the aggregation using Python and Boto3; mounts only read-only utility code, not the datasets. |
| `jupyter` | Generates/uploads sample data and inspects persistent objects independently of compute. |

This is a local demonstration of independent storage and compute lifecycles, not a distributed processing engine, automatic elasticity or a performance benchmark. Storage remains a separate service even though the containers run on the same host.

## Source code

| File | Purpose |
| --- | --- |
| [Makefile](Makefile) | Storage and compute lifecycle commands. |
| [Shared Compose](../shared/docker-compose.yml) | S3, Jupyter and compute services. |
| [Runtime](../shared/runtime/Dockerfile) | Python 3.11 runtime and Boto3/Jupyter dependencies. |
| [Compute job](../shared/scripts/compute_job.py) | Streaming CSV input, aggregation, report writing and verification. |
| [Notebook](../shared/notebooks/02-storage-compute.ipynb) | Inspect and validate persisted report with no running compute container. |

## Quick learning path

From this directory:

```bash
make demo
```

Starts storage and JupyterLab, generates and uploads the dataset, starts compute, runs the aggregation, removes compute, verifies the report and lists stored objects. Use the following steps for a live demonstration.

## Step-by-step walkthrough

### 1. Start and seed storage

```bash
make up
make seed COUNT=20000
make inspect
```

The `raw` bucket contains four headered CSV order objects and `manifest.json`; the manifest records exact row counts and delivered revenue. `curated` and `reports` are available for output. No cloud account is required.

### 2. Start compute and run the aggregation

```bash
make compute-up
make run-job
```

The compute container lists `raw/orders/`, reads CSV records via S3, filters `DELIVERED` orders, counts them and sums `amount_cents` by restaurant. The amount is represented in integer cents. The job checks input count and report totals against the manifest and writes `reports/restaurant-revenue/report.csv`, replacing that key on subsequent runs.

For the default 20,000 orders (seed 42), expected totals:

| Metric | Value |
| --- | ---: |
| Input orders | 20,000 |
| Delivered orders | 17,966 |
| Delivered revenue (cents) | 94,534,435 |

When `COUNT` changes, compare against the generated manifest instead.

### 3. Remove compute, retain data

```bash
make compute-down
make inspect
make verify-report
```

The first command stops and removes only `compute`. SeaweedFS and JupyterLab stay running. The report remains readable via the S3 API. Open [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), run `notebooks/02-storage-compute.ipynb`, and inspect the report and manifest. Verification runs in the Jupyter container, not in the removed compute container.

### 4. Recreate compute without reseeding

```bash
make compute-up
make run-job
make compute-down
make verify-report
```

The newly created container reads exactly the same persistent inputs and reproduces the same report. Compare the output before and after removal. No local compute state needs to survive.

## Further experiments

- Change `COUNT`, regenerate and upload data, and rerun the report. Validate against the new manifest.
- Compare with the [Hadoop Cluster and YARN](../hadoop-yarn-cluster/README.md) lab: contrast remote object access with block placement and data locality.
- Explain why the report is accessible after compute removal but not while object storage is stopped.

## Testing and cleanup

`make test` reruns the aggregation and validates totals with compute running. `make verify-report` checks the stored report without compute. To finish:

```bash
make compute-down
make down
```

`make down` stops shared services without deleting named volumes. Only use the chapter-level `make reset` when intentionally deleting the shared HDFS and S3 data.

## References

- [Boto3 S3 client](https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/s3.html)
- [SeaweedFS](https://github.com/seaweedfs/seaweedfs)

See [chapter validation notes](../VALIDATION.md) for completed static/unit checks and integration checks still required on a Docker host.

### Infrastructure diagnostics

Run `make doctor` to inspect Docker resources, Compose configuration, service status, and Hadoop hostname resolution (when running). `make logs` shows recent shared-stack logs. These commands do not start services or delete data. See the [shared infrastructure guide](../shared/README.md) for restart and smoke-test guidance.
