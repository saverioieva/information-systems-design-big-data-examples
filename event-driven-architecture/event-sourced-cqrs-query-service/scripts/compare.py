"""Live demo: same findOrder, live fan-out or a local CQRS read projection."""
from __future__ import annotations

import argparse
import json
import os
import time

import httpx

from scripts.demo import URLS, create, get, show, wait_for_saga

QUERY = os.getenv("QUERY_URL", "http://history:8000")
LAST_ORDER = "/shared/last-order-id"


def comparison(client: httpx.Client, oid: str, *, outage=False):
    # The happy path must agree on every business field after projection catch-up.
    order = get(client, "order", f"/orders/{oid}")
    order.raise_for_status()
    delivery = get(client, "delivery", f"/deliveries/{oid}")
    delivery.raise_for_status()
    expected = {"order_id": oid, "consumer_id": order.json()["consumer_id"],
                "restaurant_id": order.json()["restaurant_id"], "total": order.json()["total"],
                "order_status": "APPROVED", "payment_status": "AUTHORIZED",
                "kitchen_status": "APPROVED", "delivery_status": delivery.json()["status"]}
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        try:
            res = client.get(f"{QUERY}/find-order/{oid}/cqrs")
            if res.status_code == 200 and all(res.json().get(k) == v for k, v in expected.items()):
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.4)
    else:
        raise RuntimeError("Read model did not catch up; inspect query logs")
    for strategy in ("composition", "cqrs"):
        res = client.get(f"{QUERY}/find-order/{oid}/{strategy}", timeout=6)
        try:
            data = res.json()
        except ValueError:
            data = res.text
        print(f"{strategy:12s} HTTP {res.status_code}: {json.dumps(data, default=str)}")
        if strategy == "composition" and outage:
            assert res.status_code == 503, "Expected the stopped Kitchen dependency to fail"
        else:
            res.raise_for_status()
            assert all(data.get(k) == v for k, v in expected.items()), (strategy, data, expected)
            assert data["queried_services"] == ([] if strategy == "cqrs" else ["order", "accounting", "kitchen", "delivery"])
    return oid


def wait_for_delivery_view(client, oid, status, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = client.get(f"{QUERY}/find-order/{oid}/cqrs")
            if result.status_code == 200 and result.json().get("delivery_status") == status:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.4)
    raise RuntimeError(f"Projection did not reach delivery status {status}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=["compare", "compare-last", "delivery", "delivery-last", "outage-last"], default="compare")
    args = parser.parse_args()
    with httpx.Client(timeout=6) as client:
        if args.scenario in ("compare", "delivery"):
            oid = create(client, reject=False)
            with open(LAST_ORDER, "w", encoding="utf-8") as fd:
                fd.write(oid)
            wait_for_saga(client, oid, "COMPLETED")
            show(client, oid)
        else:
            with open(LAST_ORDER, encoding="utf-8") as fd:
                oid = fd.read().strip()
            wait_for_saga(client, oid, "COMPLETED")
        comparison(client, oid, outage=args.scenario == "outage-last")
        if args.scenario in ("delivery", "delivery-last"):
            wait_for_delivery_view(client, oid, "CREATED")
            for action, expected in (("start", "STARTED"), ("complete", "COMPLETED")):
                response = client.post(f"{URLS['delivery']}/deliveries/{oid}/{action}")
                response.raise_for_status()
                assert response.json()["status"] == expected
                wait_for_delivery_view(client, oid, expected)
                comparison(client, oid)
            history = get(client, "delivery", f"/events/{oid}")
            history.raise_for_status()
            assert [event["type"] for event in history.json()["events"]] == [
                "DeliveryCreated", "DeliveryStarted", "DeliveryCompleted"]
            print("PASS: delivery event stream and CQRS projection reached COMPLETED")


if __name__ == "__main__":
    main()
