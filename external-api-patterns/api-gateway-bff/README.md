# External API Gateway and Backends for Frontends (BFF)

This standalone lab supports **Chapter 6: API Gateway, API Composition and Backends for Frontends**. Four lightweight FastAPI backend services are accessed through three separately deployable edge APIs. **All data is in memory**; no database or Saga is required.

## Learning goals

1. Compare a client making four backend calls with a **single request to an API Gateway**.
2. Distinguish **request routing** from **API Composition**.
3. See why a **mobile BFF** and **browser BFF** may return different response shapes for the same Order.
4. Observe how the selected backend dependencies affect **partial failure behavior**.

## Architecture

```mermaid
flowchart TD
  C[External client] --> G[API Gateway :9206]
  M[Mobile client] --> B1[Mobile BFF :9207]
  W[Browser client] --> B2[Browser BFF :9208]
  G --> O[Order Service]
  G --> K[Kitchen Service]
  G --> D[Delivery Service]
  G --> A[Accounting Service]
  B1 --> O
  B1 --> D
  B1 --> A
  B2 --> O
  B2 --> K
  B2 --> D
  B2 --> A
```

The BFFs are **separate HTTP services / containers within the Compose stack**, not merely different URLs in one gateway. For teaching simplicity, they share the small `app/shared/clients.py` backend communication utility, but each owns its API projection.

| Endpoint | URL | Calls behind the scenes |
| --- | --- | --- |
| Routing | http://localhost:9206/orders/1001 | Only Order Service |
| API Composition | http://localhost:9206/order-details/1001 | Order, Kitchen, Delivery and Accounting |
| Mobile BFF | http://localhost:9207/orders/1001 | Order, Delivery and Accounting |
| Browser BFF | http://localhost:9208/orders/1001 | Order, Kitchen, Delivery and Accounting |

## Explore the APIs in Swagger UI

Once the stack is running (`make up`, then `make ps`), open these interactive REST documentation pages:

| API | Swagger UI |
| --- | --- |
| API Gateway | [localhost:9206/docs](http://localhost:9206/docs) |
| Mobile BFF | [localhost:9207/docs](http://localhost:9207/docs) |
| Browser BFF | [localhost:9208/docs](http://localhost:9208/docs) |
| Order Service | [localhost:8701/docs](http://localhost:8701/docs) |
| Kitchen Service | [localhost:8702/docs](http://localhost:8702/docs) |
| Delivery Service | [localhost:8703/docs](http://localhost:8703/docs) |
| Accounting Service | [localhost:8704/docs](http://localhost:8704/docs) |

Expand a GET operation, select **Try it out**, enter `1001` as `order_id`, and select **Execute**. Compare the response body and HTTP status for the routing endpoint, the composition endpoint and both BFFs. The backend pages let you inspect each individual resource independently. The following guided demos automate these same comparisons.


## Guided demo 1: routing, composition, and client-specific views

```bash
make up
make ps
make demo
```

`make demo` calls all four public URLs and checks the expected response formats:

**A. Request routing**: `GET /orders/1001` returns the Order data (`orderId`, `status`, `items`), simply forwarding the backend response. No Kitchen, Delivery or Accounting call is required.

**B. API Composition**: `GET /order-details/1001` returns one combined document with the Order and nested `kitchen`, `delivery`, `payment`. The **gateway**, not the client, performs the HTTP fan-out. The three optional backend calls run concurrently after loading the Order.

**C. Mobile BFF**: `GET /orders/1001` returns a compact response (`orderId`, `status`, `etaMinutes`, `paymentStatus`, `warnings`). The Kitchen Service is deliberately not called.

**D. Browser BFF**: `GET /orders/1001` returns the detailed view with items, kitchen, delivery and payment data.

Notice that **API Gateway and BFF describe responsibilities and deployment boundaries**; the backing HTTP services are exactly the same.

## Guided demo 2: partial failure

```bash
make demo-failure
```

The Make target **stops Kitchen temporarily and restores it afterwards**. The expected behavior is:

- Strict API Composition gateway: **HTTP 503** because a selected backend failed.
- Browser BFF: **HTTP 503** for the same reason.
- Mobile BFF: **HTTP 200** because it needs only Order, Delivery and Accounting, not Kitchen.

This demonstrates **dependency selection and explicit failure policy**, not a blanket claim that any BFF architecture automatically prevents cascading failures. The gateway deliberately does not implement a full Circuit Breaker; add timeouts, retries and breakers in a production version.

## Where to inspect the code

| Concern | File | What to look for |
| --- | --- | --- |
| Route one request | `app/gateway/app.py` | `/orders/{order_id}` |
| Compose several services | `app/gateway/app.py` + `app/shared/clients.py` | `compose_order()` and `asyncio.gather()` |
| Tailor mobile response | `app/mobile_bff/app.py` | `etaMinutes`, `paymentStatus` and limited dependencies |
| Tailor browser response | `app/web_bff/app.py` | Detailed nested fields |
| HTTP timeout/error handling | `app/shared/clients.py` | `httpx.AsyncClient`, 404 vs backend unavailable |
| Backend data | `app/order_service/main.py`, `app/kitchen_service/main.py`, etc. | Seeded Orders 1001 and 1002 |

## Compare directly with backend calls

Try the backend URLs in Swagger or via curl:

```bash
curl -s http://localhost:8701/orders/1001
curl -s http://localhost:8702/tickets/1001
curl -s http://localhost:8703/deliveries/1001
curl -s http://localhost:8704/payments/1001
```

A client implementing composition itself must issue and coordinate these requests; through the app/gateway/BFF it makes **one public request**, although the edge service still invokes several private services.

## Running tests and stopping

```bash
# Local test dependencies, if not already installed:
python3 -m pip install -r requirements-edge.txt
make test
make logs
make down
```

`make test` executes mock-HTTP tests for aggregation, missing orders, selected dependencies and failures; it does not require Docker. `make demo` and `make demo-failure` **do** require a running Docker stack.

## Scope and limitations

- This is an edge architecture exercise, **not an implementation of a production security gateway**. Auth, rate limits, circuit breakers, tracing and service discovery are discussed in slides but intentionally out of scope here.
- BFF ownership is a team/process decision as well as a deployment choice. Here the services are independently runnable, even though the course shares utility code.
- No persistence, CQRS, broker, saga or GraphQL is needed for this lab. The next lab demonstrates **GraphQL as an API-composition layer**, not as a replacement for CQRS.

## Application package layout

All application packages are under `app/`, with a dedicated directory for each backend service and gateway. Service-specific Dockerfiles and requirements remain beside the corresponding implementation. Demo scripts and tests stay outside `app/`.
