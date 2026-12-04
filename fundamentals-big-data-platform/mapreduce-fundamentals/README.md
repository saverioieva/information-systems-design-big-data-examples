# MapReduce Fundamentals — Word Count in a Microservice

Part of [Chapter 7 — Fundamentals of a Modern Big Data Platform](../README.md).

## What this example demonstrates
Map, shuffle, reduce, and an optional local combiner. MongoDB stores raw documents; one Python process performs all computation. This is **not a distributed processing engine**.

## Quick Demo (10 minutes)

```bash
make demo
```

This starts the Docker services, seeds three documents, and displays the actual outputs of Map, Shuffle and Reduce in the terminal. The stages remain individually executable (`make map`, `make shuffle`, `make reduce`). On a clean dataset:

| Document | Text |
|---|---|
| a | Big data big |
| b | Data cloud |
| c | Cloud data data |

**Expected:** eight intermediate pairs, grouped by word; final counts `data: 4, big: 2, cloud: 2`. Explain why all values associated with a word must be grouped before summing. Inspect Mongo Express or Swagger if useful. No combiner, failure recovery or API implementation detail is required for this demo.

Repeating `make demo` replaces only the three sample documents; other documents remain and are included in the result. For the exact three-document output, use a fresh lab volume. `make reset` deletes all lab documents; use it only if they are disposable. Finish with `make down`.

## Requirements and services
Docker Compose v2 and Make. Swagger: <http://localhost:8007/docs>; Mongo Express: <http://localhost:8086>. Local-only unauthenticated demo. No host Python required.

## Architecture
```mermaid
flowchart LR
 Client --> API[FastAPI]
 API --> DB[(MongoDB)]
 DB --> M[Map] --> S[Shuffle] --> R[Reduce] --> API
```

## Project structure
`app/wordcount.py` is pure computation; `app/main.py` provides REST and persistence; `app/demo.py` is the containerized CLI; `tests/` covers the model.

## Advanced Experiments (optional)
1. Seed three documents (repeating the command replaces the same names). Inspect `lab.documents` in Mongo Express.
2. `make map` emits 8 pairs. `make shuffle` groups by word. `make reduce` yields `data: 4, big: 2, cloud: 2`.
3. `make compare-combiner` reduces 8 intermediate pairs to 6 without changing the result. Inspect the map and combiner code.
4. In Swagger submit an empty document or new punctuation-heavy text, then run `/wordcount`. Use `top_n` to inspect only the highest counts.
5. Stop MongoDB with `docker compose stop mongo`; API calls fail rather than returning fabricated results. Restart with `make up`.

## What this example does not demonstrate
No distributed scheduling, remote shuffle, bounded-memory processing or distributed fault tolerance. Intermediate endpoints recompute from the current input; do not modify it between steps.

## Testing and clean up
`make test` executes pure unit tests inside Docker. `make down` retains documents; `make reset` deletes the lab volume.

After a fresh reset and start, `make smoke` seeds and asserts the exact expected counts.
