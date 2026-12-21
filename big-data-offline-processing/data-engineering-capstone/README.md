# Optional — FTGO Data Engineering Capstone

Part of [Chapter 8 — Distributed Data Processing and Analytics](../README.md). Run commands from this lab directory unless otherwise indicated.

Bridge the Big Data platform to Data Science: prepare a clean, reusable analytical dataset rather than train a model. Reuse the same seeded CSVs on S3 and the Spark cluster; no extra framework or streaming infrastructure.

## Quick learning path

```bash
make up
make seed COUNT=20000
make test
# optional headless execution: make notebook
```

Run [11-data-engineering-capstone.ipynb](notebooks/11-data-engineering-capstone.ipynb) interactively in [JupyterLab](http://localhost:8888/lab?token=bigdata-lab), using a fresh kernel. Alternatively, `make notebook` executes it headlessly.

## Architecture

```mermaid
flowchart LR
 R[(S3 raw CSV)] --> S[PySpark validation and aggregation]
 S --> P[(Partitioned Parquet)]
 P --> N[JupyterLab bounded analysis]
```

## Complete walkthrough

Read raw orders, reject invalid identifiers/amounts, deduplicate, create restaurant/day features (delivered count, revenue and mean delivery time), persist to `s3a://curated/features/`, and chart a bounded daily summary. The synthetic source is clean by default, so deliberately inject invalid/duplicate records as an exercise. Discuss chronological splits and prediction-time data leakage; do not train a model or claim the features are valid predictors without defining the prediction task. `make test` checks the underlying Spark/S3 path; the notebook executes the complete feature pipeline. End the Spark session and shut down the kernel. `make down` stops the shared stack and preserves data.

### Infrastructure diagnostics

Run `make doctor` to inspect Docker resources, Compose configuration, service status, and Hadoop hostname resolution (when running). `make logs` shows recent shared-stack logs. These commands do not start services or delete data. See the [shared infrastructure guide](../shared/README.md) for restart and smoke-test guidance.
