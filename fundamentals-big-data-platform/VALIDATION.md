# Validation report — introductory edition

This edition preserves the four original teaching implementations, adds a short `make demo` workflow to each, and removes the duplicated HDFS project in favor of the existing Chapter 8 cluster.

## Checks actually performed

| Lab | Unit tests passed | Python syntax | YAML and referenced local mounts | Make dry-run |
|---|---:|---|---|---|
| MapReduce Fundamentals | 3 | PASS | PASS | PASS |
| Distributed MapReduce | 4 | PASS | PASS | PASS |
| Data Storage Patterns | 3 | PASS | PASS | PASS |
| Stream Processing Fundamentals | 4 | PASS | PASS | PASS |
| **Total** | **14** | **29 Python files** | **4 Compose files** | **64 targets, including root targets** |

Unit tests were executed using host Python in the authoring environment. They exercise pure computation and one mocked API walkthrough; they do not start services or validate the network stack. YAML parsing is not equivalent to `docker compose config`. Make dry-runs check command expansion, not actual execution. The classroom datasets and expected word counts/window totals were tested.

## Runtime checks still required

Docker CLI and daemon were not available in the authoring environment. Image pulls, builds, service startup, health checks, actual integration tests, timings, scaling and failure demonstrations were **not** executed. The stated classroom durations are estimates after initial preparation.

On the target machine, in each of the four lab directories, run:

```bash
docker compose config --quiet
make up
make test
make demo
make down
```

Expected classroom results on fresh data: MapReduce yields `data: 4, big: 2, cloud: 2`; the default distributed job yields `big: 24, data: 12, cloud: 12` for both mapper configurations; the storage demo produces 9 raw records and 6 curated facts; the streaming demo receives 8 events, accepts 7, and sums 14000 cents in disjoint tumbling windows. Each demo contains runtime assertions comparing the relevant results. MapReduce also preserves and includes any additional documents already present in the lab database.

Optional: run `make smoke` in the local MapReduce (fresh sample dataset), storage and streaming labs. The distributed `make run-job` already compares the result to the local reference. Optional failure/recovery and replay scenarios should be validated separately before using them in class.

Only use `make reset` to delete disposable demo volumes. The storage demo intentionally replaces its previous snapshot.
