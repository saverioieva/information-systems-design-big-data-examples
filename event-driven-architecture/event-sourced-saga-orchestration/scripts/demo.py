"""Public runnable scenario: no direct database access or hidden test gates."""
from __future__ import annotations

import argparse
import json
import os
import time

import httpx
import pika

from app.domain import message
from app.shared.messaging import EXCHANGE

URLS = {
    "order": os.getenv("ORDER_URL", "http://order:8000"),
    "accounting": os.getenv("ACCOUNTING_URL", "http://accounting:8000"),
    "kitchen": os.getenv("KITCHEN_URL", "http://kitchen:8000"),
    "delivery": os.getenv("DELIVERY_URL", "http://delivery:8000"),
    "orchestrator": os.getenv("SAGA_URL", "http://orchestrator:8000"),
}


def get(client, role, path):
    return client.get(URLS[role] + path)


def wait_for_saga(client, oid, expected, timeout=65):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            response = get(client, "orchestrator", f"/sagas/{oid}")
            if response.status_code == 200:
                state = response.json()
                if state["status"] == expected:
                    return state
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Saga for {oid} did not reach {expected}; inspect docker compose logs")


def show(client, oid):
    paths = {"order": "orders", "accounting": "internal/authorizations",
             "kitchen": "internal/tickets", "delivery": "deliveries", "orchestrator": "sagas"}
    for role, path in paths.items():
        response = get(client, role, f"/{path}/{oid}")
        if response.status_code == 404:
            print(f"{role:13s} NOT_STARTED")
            continue
        response.raise_for_status()
        state = response.json()
        response = get(client, role, f"/events/{oid}")
        response.raise_for_status()
        events = response.json()["events"]
        print(f"{role:13s} state={state['status']:12s} v={state['version']:<2} events={[ev['type'] for ev in events]}")


def wait_for_step(client, oid, expected, timeout=65):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = get(client, "orchestrator", f"/sagas/{oid}")
        if response.status_code == 200 and response.json().get("step") == expected:
            return response.json()
        time.sleep(0.5)
    raise RuntimeError(f"Saga for {oid} did not reach {expected}")


def finish_delivery(client, oid):
    for action, expected in (("start", "STARTED"), ("complete", "COMPLETED")):
        for _ in range(2):  # repeat command to demonstrate idempotent domain transitions
            response = client.post(URLS["delivery"] + f"/deliveries/{oid}/{action}")
            response.raise_for_status()
            assert response.json()["status"] == expected
    assert [ev["type"] for ev in get(client, "delivery", f"/events/{oid}").json()["events"]] == [
        "DeliveryCreated", "DeliveryStarted", "DeliveryCompleted"]
    show(client, oid)
    print("PASS: autonomous Delivery lifecycle completed; no additional Saga steps")


def send_duplicate(oid, event_data):
    duplicate = message("order.created", oid, event_data)
    url = os.getenv("RABBITMQ_URL", "amqp://lab:lab@rabbit:5672/%2F")
    conn = pika.BlockingConnection(pika.URLParameters(url))
    try:
        channel = conn.channel()
        channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
        channel.confirm_delivery()
        channel.basic_publish(exchange=EXCHANGE, routing_key="order.created",
                              body=json.dumps(duplicate), mandatory=True,
                              properties=pika.BasicProperties(delivery_mode=2))
    finally:
        conn.close()


def publish_command(envelope):
    """Publish a deliberate duplicate or a new idempotent business request."""
    url = os.getenv("RABBITMQ_URL", "amqp://lab:lab@rabbit:5672/%2F")
    conn = pika.BlockingConnection(pika.URLParameters(url))
    try:
        channel = conn.channel()
        channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
        channel.confirm_delivery()
        channel.basic_publish(
            exchange=EXCHANGE, routing_key=envelope["type"],
            body=json.dumps(envelope).encode("utf-8"), mandatory=True,
            properties=pika.BasicProperties(delivery_mode=2, message_id=envelope["message_id"]),
        )
    finally:
        conn.close()


def accounting_events(client, oid):
    response = get(client, "accounting", f"/events/{oid}")
    response.raise_for_status()
    return response.json()["events"]


def await_accounting_events(client, oid, count, timeout=45):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            events = accounting_events(client, oid)
            if len(events) >= count:
                return events
        except httpx.HTTPError:
            pass
        time.sleep(0.3)
    raise RuntimeError(f"Expected {count} Accounting events for {oid}; check RabbitMQ/Accounting logs")


def demo_pseudo_start(client):
    oid = create(client, reject=False)
    os.makedirs("/shared", exist_ok=True)
    with open("/shared/pseudo-event-order-id", "w", encoding="utf-8") as fd:
        fd.write(oid)
    events = await_accounting_events(client, oid, 2)
    assert [ev["type"] for ev in events] == ["AccountValidated", "SagaReplyRequestedEvent"]
    intent = events[-1]["data"]
    assert intent["reply"]["type"] == "reply.account.validated"
    assert get(client, "orchestrator", f"/sagas/{oid}").json()["step"] == "VALIDATING"
    order_data = get(client, "order", f"/events/{oid}").json()["events"][0]["data"]
    original = message("command.account.validate", oid, order_data, saga_id=f"saga:{oid}")
    assert original["message_id"] == intent["causation_message_id"]
    publish_command(original)
    time.sleep(1.5)
    assert len(accounting_events(client, oid)) == 2
    independent = message("command.account.validate", oid, order_data, saga_id=f"saga:{oid}", seed="distinct-validation-request")
    publish_command(independent)
    events = await_accounting_events(client, oid, 3)
    assert [ev["type"] for ev in events] == ["AccountValidated", "SagaReplyRequestedEvent", "SagaReplyRequestedEvent"]
    assert events[-1]["data"]["causation_message_id"] == independent["message_id"]
    print("PASS: validation committed; two durable reply intents; duplicate inbox delivery ignored; Saga still VALIDATING")


def demo_pseudo_finish(client):
    with open("/shared/pseudo-event-order-id", encoding="utf-8") as fd:
        oid = fd.read().strip()
    wait_for_saga(client, oid, "COMPLETED")
    events = accounting_events(client, oid)
    assert [ev["type"] for ev in events] == ["AccountValidated", "SagaReplyRequestedEvent", "SagaReplyRequestedEvent",
                                               "AccountAuthorized", "SagaReplyRequestedEvent"]
    replies = [ev["data"]["reply"]["message_id"] for ev in events if ev["type"] == "SagaReplyRequestedEvent"]
    assert len(set(replies)) == 3
    until = time.monotonic() + 20
    while time.monotonic() < until:
        stats = get(client, "accounting", "/internal/stats").json()
        if stats["pseudo_reply_pending"] == 0:
            break
        time.sleep(0.4)
    assert stats["pseudo_reply_pending"] == 0, stats
    assert stats["pseudo_reply_published"] >= 3, stats
    show(client, oid)
    print("PASS: all three persisted reply intents published; Saga completed; stale reply did not advance it twice")


def create(client, reject=False, reject_account=False, reject_payment=False):
    payload = {"consumer_id": "consumer-101", "restaurant_id": "restaurant-4",
               "items": [{"menu_item_id": "pizza", "name": "Pizza", "price": 14.0, "quantity": 1},
                         {"menu_item_id": "water", "name": "Water", "price": 2.0, "quantity": 2}],
               "reject_kitchen": reject, "reject_account": reject_account, "reject_payment": reject_payment}
    response = client.post(URLS["order"] + "/orders", json=payload)
    response.raise_for_status()
    oid = response.json()["order_id"]
    print("Created Order", oid, "reject_kitchen=", reject, "reject_account=", reject_account, "reject_payment=", reject_payment)
    return oid


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=["happy", "compensation", "reject-account", "reject-kitchen",
                        "create-only", "wait-started", "show-last", "wait-delivery", "show-delivery-retry", "delivery", "pseudo-start", "pseudo-finish"], default="happy")
    args = parser.parse_args()
    with httpx.Client(timeout=5) as client:
        if args.scenario == "pseudo-start":
            demo_pseudo_start(client)
            return
        if args.scenario == "pseudo-finish":
            demo_pseudo_finish(client)
            return
        if args.scenario in ("wait-started", "show-last", "wait-delivery", "show-delivery-retry"):
            with open("/shared/last-order-id", encoding="utf-8") as fd:
                oid = fd.read().strip()
            if args.scenario == "wait-started":
                wait_for_step(client, oid, "VALIDATING")
                print("PASS: Saga waits for account validation; state is durable")
                return
            if args.scenario == "wait-delivery":
                state = wait_for_step(client, oid, "CREATING_DELIVERY")
                assert state["status"] == "RUNNING"
                assert get(client, "order", f"/orders/{oid}").json()["status"] == "APPROVED"
                assert get(client, "accounting", f"/internal/authorizations/{oid}").json()["status"] == "AUTHORIZED"
                assert get(client, "kitchen", f"/internal/tickets/{oid}").json()["status"] == "APPROVED"
                print("PASS: pivot passed; Saga waits at CREATING_DELIVERY; no compensation")
                return
            wait_for_saga(client, oid, "COMPLETED")
            show(client, oid)
            if args.scenario == "show-delivery-retry":
                events = get(client, "delivery", f"/events/{oid}").json()["events"]
                assert [ev["type"] for ev in events] == ["DeliveryCreated"]
                print("PASS: recovery created exactly one Delivery aggregate; Saga completed")
                return
            before = get(client, "orchestrator", f"/events/{oid}").json()["events"]
            original = get(client, "order", f"/events/{oid}").json()["events"][0]["data"]
            send_duplicate(oid, original)
            time.sleep(2)
            assert before == get(client, "orchestrator", f"/events/{oid}").json()["events"]
            print("PASS: recovered Saga unchanged after duplicate OrderCreated")
            return
        failure = args.scenario in ("compensation", "reject-account", "reject-kitchen")
        oid = create(client, reject=args.scenario == "reject-kitchen", reject_account=args.scenario == "reject-account",
                     reject_payment=args.scenario == "compensation")
        if args.scenario == "create-only":
            os.makedirs("/shared", exist_ok=True)
            with open("/shared/last-order-id", "w", encoding="utf-8") as fd:
                fd.write(oid)
            return
        wait_for_saga(client, oid, "COMPENSATED" if failure else "COMPLETED")
        show(client, oid)
        assert get(client, "order", f"/orders/{oid}").json()["status"] == ("CANCELLED" if failure else "APPROVED")
        if failure:
            assert get(client, "delivery", f"/deliveries/{oid}").status_code == 404
            if args.scenario == "compensation":
                assert get(client, "accounting", f"/internal/authorizations/{oid}").json()["status"] == "DECLINED"
                assert get(client, "kitchen", f"/internal/tickets/{oid}").json()["status"] == "REJECTED"
            print("PASS: pre-pivot rejection; no delivery created")
        else:
            assert get(client, "delivery", f"/deliveries/{oid}").json()["status"] == "CREATED"
            if args.scenario == "delivery":
                before = get(client, "orchestrator", f"/events/{oid}").json()["events"]
                finish_delivery(client, oid)
                assert before == get(client, "orchestrator", f"/events/{oid}").json()["events"]
            print("PASS: Saga COMPLETED")


if __name__ == "__main__":
    main()
