"""Student-facing demos: follow cross-service integration events, not Saga commands."""
from __future__ import annotations

import argparse
import json
import os
import time

import httpx
import pika

from lab.domain import integration_message
from lab.messaging import EXCHANGE

URLS = {
    "order": os.getenv("ORDER_URL", "http://order:8000"),
    "accounting": os.getenv("ACCOUNTING_URL", "http://accounting:8000"),
    "kitchen": os.getenv("KITCHEN_URL", "http://kitchen:8000"),
}


def get(client, role, path):
    r = client.get(URLS[role] + path)
    r.raise_for_status()
    return r.json()


def create(client, reject):
    body = {
        "consumer_id": "consumer-101", "restaurant_id": "restaurant-4",
        "items": [{"menu_item_id": "pizza", "name": "Pizza", "price": 14, "quantity": 1},
                  {"menu_item_id": "water", "name": "Water", "price": 2, "quantity": 2}],
        "reject_kitchen": reject,
    }
    r = client.post(URLS["order"] + "/orders", json=body)
    r.raise_for_status()
    oid = r.json()["order_id"]
    print(f"ORDER_ID={oid}; reject_kitchen={reject}", flush=True)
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


def summarize(client, oid):
    for role, url in URLS.items():
        path = (f"/orders/{oid}" if role == "order" else
                f"/internal/authorizations/{oid}" if role == "accounting" else
                f"/internal/tickets/{oid}")
        state = get(client, role, path)
        events = get(client, role, f"/events/{oid}")["events"]
        print(f"{role:12} status={state['status']:11} version={state['version']} "
              f"events={[x['type'] for x in events]}", flush=True)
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
    parser.add_argument("--scenario", choices=["happy", "compensation", "duplicate", "create-only", "show-last"],
                        default="happy")
    args = parser.parse_args()
    with httpx.Client(timeout=8) as client:
        if args.scenario == "show-last":
            oid = open("/shared/last-order-id", encoding="utf-8").read().strip()
            await_final(client, oid, "APPROVED")
            summarize(client, oid)
            print("PASS: durable RabbitMQ delivery completed after Kitchen restarted")
            return
        reject = args.scenario == "compensation"
        oid = create(client, reject)
        if args.scenario == "create-only":
            os.makedirs("/shared", exist_ok=True)
            with open("/shared/last-order-id", "w", encoding="utf-8") as output:
                output.write(oid)
            print("Kitchen is stopped: its durable queue will retain integration.accounting.authorized")
            return
        expected = "CANCELLED" if reject else "APPROVED"
        await_final(client, oid, expected)
        summarize(client, oid)
        if args.scenario == "duplicate":
            before = get(client, "accounting", f"/events/{oid}")["events"]
            redeliver_original_event(client, oid)
            time.sleep(2)
            after = get(client, "accounting", f"/events/{oid}")["events"]
            assert len(before) == len(after), "Duplicate created new accounting events"
            print("PASS: same message_id was ignored by Accounting Inbox")
        else:
            print(f"PASS: decentralized choreography reached {expected}")


if __name__ == "__main__":
    main()
