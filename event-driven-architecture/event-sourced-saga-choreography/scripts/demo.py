"""Student-facing demos: follow cross-service integration events, not Saga commands."""
from __future__ import annotations

import argparse
import json
import os
import time

import httpx
import pika

from app.domain import integration_message
from app.shared.messaging import EXCHANGE

URLS = {
    "order": os.getenv("ORDER_URL", "http://order:8000"),
    "accounting": os.getenv("ACCOUNTING_URL", "http://accounting:8000"),
    "kitchen": os.getenv("KITCHEN_URL", "http://kitchen:8000"),
    "delivery": os.getenv("DELIVERY_URL", "http://delivery:8000"),
}


def get(client, role, path):
    r = client.get(URLS[role] + path)
    r.raise_for_status()
    return r.json()


def create(client, reject=False, reject_account=False, reject_payment=False):
    body = {
        "consumer_id": "consumer-101", "restaurant_id": "restaurant-4",
        "items": [{"menu_item_id": "pizza", "name": "Pizza", "price": 14, "quantity": 1},
                  {"menu_item_id": "water", "name": "Water", "price": 2, "quantity": 2}],
        "reject_kitchen": reject, "reject_account": reject_account, "reject_payment": reject_payment,
    }
    r = client.post(URLS["order"] + "/orders", json=body)
    r.raise_for_status()
    oid = r.json()["order_id"]
    print(f"ORDER_ID={oid}; reject_kitchen={reject}; reject_account={reject_account}; reject_payment={reject_payment}", flush=True)
    return oid


def await_final(client, oid, expected, timeout=75):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            order = get(client, "order", f"/orders/{oid}")
            if order.get("status") == expected:
                return order
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Order {oid} did not reach {expected}; inspect 'make logs' and Adminer")


def wait_delivery(client, oid, timeout=65):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            result = get(client, "delivery", f"/deliveries/{oid}")
            if result["status"] == "CREATED":
                return result
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise RuntimeError("Delivery was not created; inspect the participant queues")


def summarize(client, oid):
    paths = {"order": "orders", "accounting": "internal/authorizations",
             "kitchen": "internal/tickets", "delivery": "deliveries"}
    for role, path in paths.items():
        response = client.get(URLS[role] + f"/{path}/{oid}")
        if response.status_code == 404:
            print(f"{role:13s} NOT_STARTED")
            continue
        response.raise_for_status()
        state = response.json()
        events = get(client, role, f"/events/{oid}")["events"]
        print(f"{role:12} status={state['status']:11} version={state['version']} events={[x['type'] for x in events]}")
    print("There is NO Saga Orchestrator and NO global Saga event stream.")


def redeliver_original_event(client, oid):
    records = get(client, "order", f"/events/{oid}")["events"]
    assert records[0]["type"] == "OrderCreated"
    record = records[0]
    outgoing = integration_message("order", "OrderCreated", oid,
                                   record["version"], record["event_id"], record["data"])
    conn = pika.BlockingConnection(pika.URLParameters(
        os.getenv("RABBITMQ_URL", "amqp://lab:lab@rabbit:5672/%2F")))
    try:
        channel = conn.channel()
        channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
        channel.confirm_delivery()
        channel.basic_publish(exchange=EXCHANGE, routing_key=outgoing["type"],
                              body=json.dumps(outgoing).encode("utf-8"), mandatory=True,
                              properties=pika.BasicProperties(delivery_mode=2, message_id=outgoing["message_id"]))
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=["happy", "compensation", "reject-account", "reject-kitchen", "duplicate",
                        "create-only", "show-last", "wait-delivery", "delivery"], default="happy")
    args = parser.parse_args()
    with httpx.Client(timeout=8) as client:
        if args.scenario in ("show-last", "wait-delivery"):
            with open("/shared/last-order-id", encoding="utf-8") as fd:
                oid = fd.read().strip()
            await_final(client, oid, "APPROVED")
            if args.scenario == "wait-delivery":
                assert get(client, "accounting", f"/internal/authorizations/{oid}")["status"] == "AUTHORIZED"
                assert get(client, "kitchen", f"/internal/tickets/{oid}")["status"] == "APPROVED"
                print("PASS: post-pivot order approved while Delivery is offline; its queue retains OrderApproved")
                return
            wait_delivery(client, oid)
            summarize(client, oid)
            assert [ev["type"] for ev in get(client, "delivery", f"/events/{oid}")["events"]] == ["DeliveryCreated"]
            print("PASS: durable delivery completed after the participant restarted")
            return
        failure = args.scenario in ("compensation", "reject-account", "reject-kitchen")
        oid = create(client, reject=args.scenario == "reject-kitchen", reject_account=args.scenario == "reject-account",
                     reject_payment=args.scenario == "compensation")
        if args.scenario == "create-only":
            os.makedirs("/shared", exist_ok=True)
            with open("/shared/last-order-id", "w", encoding="utf-8") as output:
                output.write(oid)
            return
        expected = "CANCELLED" if failure else "APPROVED"
        await_final(client, oid, expected)
        if failure:
            assert client.get(URLS["delivery"] + f"/deliveries/{oid}").status_code == 404
            if args.scenario == "compensation":
                assert get(client, "accounting", f"/internal/authorizations/{oid}")["status"] == "DECLINED"
                assert get(client, "kitchen", f"/internal/tickets/{oid}")["status"] == "REJECTED"
        else:
            wait_delivery(client, oid)
        summarize(client, oid)
        if args.scenario == "duplicate":
            before = get(client, "accounting", f"/events/{oid}")["events"]
            redeliver_original_event(client, oid)
            time.sleep(2)
            assert before == get(client, "accounting", f"/events/{oid}")["events"]
            print("PASS: same message_id ignored by Accounting Inbox")
        elif args.scenario == "delivery":
            for action, status in (("start", "STARTED"), ("complete", "COMPLETED")):
                for _ in range(2):
                    result = client.post(URLS["delivery"] + f"/deliveries/{oid}/{action}")
                    result.raise_for_status()
                    assert result.json()["status"] == status
            assert [ev["type"] for ev in get(client, "delivery", f"/events/{oid}")["events"]] == ["DeliveryCreated", "DeliveryStarted", "DeliveryCompleted"]
            summarize(client, oid)
        print(f"PASS: decentralized choreography reached {expected}")

if __name__ == "__main__":
    main()
