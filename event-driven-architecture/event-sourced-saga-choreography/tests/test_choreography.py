"""No broker required: exercise real adapters, local decisions, replay and integration messages."""
from __future__ import annotations

from dataclasses import dataclass, field
import pytest

from lab.domain import (AuthorizeAccount, CreateOrder, Decision, evolve, integration_message,
                        process, stable_id)
from lab.handlers import create_order, handle_delivery
from lab.choreography_handlers import HANDLERS


@dataclass
class FakeEventStore:
    role: str
    histories: dict[str, list[dict]] = field(default_factory=dict)
    seen: set[str] = field(default_factory=set)
    outbox: list[dict] = field(default_factory=list)
    calls: list[tuple] = field(default_factory=list)

    def execute(self, *, role, aggregate_type, aggregate_id, message_id, decide):
        assert role == self.role
        history = self.histories.setdefault(aggregate_id, [])
        state = evolve(role, history)
        self.calls.append((role, aggregate_type, aggregate_id, message_id))
        if message_id is not None and message_id in self.seen:
            return state, False
        decision = decide(state)
        for kind, data in decision.events:
            version = len(history) + 1
            eid = stable_id(role, aggregate_id, kind, str(version))
            history.append({"event_id": eid, "type": kind, "data": data, "version": version})
            notification = integration_message(role, kind, aggregate_id, version, eid, data)
            if notification:
                self.outbox.append(notification)
        assert decision.messages == []  # no orchestration commands or replies
        if message_id is not None:
            self.seen.add(message_id)
        return evolve(role, history), True


def run(reject):
    stores = {role: FakeEventStore(role) for role in ("order", "accounting", "kitchen")}
    state = create_order(stores["order"], {
        "consumer_id": "c1", "restaurant_id": "restaurant-4",
        "items": [{"price": 10, "quantity": 2}], "reject_kitchen": reject,
    })
    oid = state["order_id"]
    queue = list(stores["order"].outbox)
    trace = []
    while queue:
        assert len(trace) < 15, "Choreography event cycle!"
        event = queue.pop(0)
        trace.append(event["type"])
        matching_roles = [role for role, handler in HANDLERS.items() if event["type"] in handler.subscriptions]
        for role in matching_roles:
            before = len(stores[role].outbox)
            assert handle_delivery(stores[role], role, event)
            queue.extend(stores[role].outbox[before:])
    return stores, oid, trace


@pytest.mark.parametrize("reject, order_status, accounting_status, expected_trace", [
    (False, "APPROVED", "AUTHORIZED", [
        "integration.order.created", "integration.accounting.authorized",
        "integration.kitchen.accepted",
    ]),
    (True, "CANCELLED", "VOIDED", [
        "integration.order.created", "integration.accounting.authorized",
        "integration.kitchen.rejected", "integration.accounting.voided",

    ]),
])
def test_complete_choreography_with_local_es_stores(reject, order_status, accounting_status, expected_trace):
    stores, oid, trace = run(reject)
    assert trace == expected_trace
    assert evolve("order", stores["order"].histories[oid])["status"] == order_status
    assert evolve("accounting", stores["accounting"].histories[oid])["status"] == accounting_status
    assert evolve("kitchen", stores["kitchen"].histories[oid])["status"] == (
        "REJECTED" if reject else "ACCEPTED")
    assert len(stores) == 3
    assert all("SagaOrchestrator" not in str(event) for store in stores.values()
               for stream in store.histories.values() for event in stream)


def test_duplicate_event_is_discarded_by_accounting_inbox():
    stores, oid, _ = run(False)
    first = stores["order"].outbox[0]
    before = list(stores["accounting"].histories[oid])
    assert handle_delivery(stores["accounting"], "accounting", first) is False
    assert stores["accounting"].histories[oid] == before
    assert len(stores["accounting"].outbox) == 1


def test_distinct_event_can_be_processed_without_new_domain_event():
    stores, oid, _ = run(False)
    original = stores["order"].outbox[0]
    new = {**original, "message_id": stable_id("new-message")}
    assert handle_delivery(stores["accounting"], "accounting", new)
    assert len(stores["accounting"].histories[oid]) == 1
    assert len(stores["accounting"].seen) == 2
    assert len(stores["accounting"].outbox) == 1  # no duplicate business fact


def test_aggregate_only_proposes_events_no_transport():
    command = AuthorizeAccount("o-1", 12, "restaurant-4", False)
    decision = process(command, {"exists": False, "version": 0})
    assert isinstance(decision, Decision)
    assert decision.events[0][0] == "AccountAuthorized"
    assert decision.events[0][1]["restaurant_id"] == "restaurant-4"
    assert decision.messages == []


def test_handlers_reject_unexpected_integration_events():
    fake = FakeEventStore("kitchen")
    with pytest.raises(ValueError, match="Unexpected Kitchen"):
        handle_delivery(fake, "kitchen", {"type": "integration.order.created",
             "order_id": "o1", "message_id": stable_id("m"), "data": {}})


def test_every_published_integration_event_has_an_explicit_subscriber():
    """A mandatory RabbitMQ publish cannot silently drop a terminal notification."""
    from lab.domain import INTEGRATION_EVENTS
    # Binding rules are derived from these same handler subscriptions in messaging.py.
    bindings = {name for handler in HANDLERS.values() for name in handler.subscriptions}
    assert set(INTEGRATION_EVENTS.values()) == bindings
    assert all(name.startswith("integration.") for name in bindings)
    assert "OrderApproved" not in INTEGRATION_EVENTS
    assert "OrderCancelled" not in INTEGRATION_EVENTS
