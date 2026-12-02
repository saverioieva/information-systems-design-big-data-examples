"""Exercise the real local decisions, handlers and replay without a broker/database."""
from dataclasses import dataclass, field

import pytest
from app.domain import (CreateDelivery, StartDelivery, CompleteDelivery, ValidateAccount, AuthorizeAccount,
                        ApproveOrder, ApproveTicket, CreateTicket, RejectTicket, CancelOrder,
                        evolve, integration_message, stable_id, process)
from app.handlers import create_order, handle_delivery


@dataclass
class MemoryStore:
    role: str
    histories: dict = field(default_factory=dict)
    seen: set = field(default_factory=set)
    outbox: list = field(default_factory=list)
    integration: list = field(default_factory=list)

    def execute(self, *, role, aggregate_type, aggregate_id, message_id, decide):
        assert role == self.role
        stream = self.histories.setdefault(aggregate_id, [])
        state = evolve(role, stream)
        if message_id is not None and message_id in self.seen:
            return state, False
        decision = decide(state)
        for kind, data in decision.events:
            version = len(stream) + 1
            eid = stable_id(role, aggregate_id, str(version))
            stream.append({"type": kind, "data": data, "version": version, "event_id": eid})
            outgoing = integration_message(role, kind, aggregate_id, version, eid, data)
            if outgoing:
                self.integration.append(outgoing)
        self.outbox.extend(decision.messages)
        if message_id is not None:
            self.seen.add(message_id)
        return evolve(role, stream), True

    def state(self, oid):
        return evolve(self.role, self.histories.get(oid, []))

    def kinds(self, oid):
        return [e["type"] for e in self.histories.get(oid, [])]


def order_payload(**flags):
    return {"consumer_id": "c", "restaurant_id": "r", "items": [{"menu_item_id": "pizza", "name": "Pizza", "price": 10, "quantity": 2}], **flags}


def test_aggregate_requires_preconditions_and_idempotent_transitions():
    empty = {"exists": False, "version": 0}
    for invalid in (AuthorizeAccount("o", 20), ApproveOrder("o"), ApproveTicket("o"), StartDelivery("o"), CompleteDelivery("o")):
        with pytest.raises(ValueError):
            process(invalid, empty)
    result = process(ValidateAccount("o", {"total": 20}), empty)
    assert result.messages == []
    assert result.events[0][0] == "AccountValidated"
    store = MemoryStore("delivery")
    for command in [CreateDelivery("o"), CreateDelivery("o"), StartDelivery("o"), StartDelivery("o"),
                    CompleteDelivery("o"), CompleteDelivery("o"), StartDelivery("o")]:
        store.execute(role="delivery", aggregate_type="Delivery", aggregate_id="o", message_id=None,
                      decide=lambda state: process(command, state))
    assert store.state("o")["status"] == "COMPLETED"
    assert store.kinds("o") == ["DeliveryCreated", "DeliveryStarted", "DeliveryCompleted"]
    assert [ev["version"] for ev in store.integration] == [1, 2, 3]


@pytest.mark.parametrize("flags,payment,kitchen,order,delivery", [
    ({}, "AUTHORIZED", "APPROVED", "APPROVED", "CREATED"),
    ({"reject_account": True}, "INVALID", None, "CANCELLED", None),
    ({"reject_kitchen": True}, "VALIDATED", "REJECTED", "CANCELLED", None),
    ({"reject_payment": True}, "DECLINED", "REJECTED", "CANCELLED", None),
])
def test_all_business_paths(flags, payment, kitchen, order, delivery):
    stores, oid, trace, _ = run(flags)
    for role, expected in (("accounting", payment), ("kitchen", kitchen), ("order", order), ("delivery", delivery)):
        assert stores[role].state(oid).get("status") == expected
    if delivery:
        assert stores["order"].kinds(oid) == ["OrderCreated", "OrderApproved"]
        assert stores["accounting"].kinds(oid) == ["AccountValidated", "AccountAuthorized"]
        assert stores["kitchen"].kinds(oid) == ["TicketCreated", "TicketApproved"]
        assert stores["delivery"].kinds(oid) == ["DeliveryCreated"]
    elif flags.get("reject_payment"):
        assert stores["kitchen"].kinds(oid) == ["TicketCreated", "TicketRejected"]
        assert stores["accounting"].kinds(oid) == ["AccountValidated", "AccountAuthorizationFailed"]
    elif flags.get("reject_kitchen"):
        assert stores["kitchen"].kinds(oid) == ["TicketCreationFailed"]
        assert stores["accounting"].kinds(oid) == ["AccountValidated"]
    else:
        assert stores["accounting"].kinds(oid) == ["AccountValidationFailed"]
    assert "AuthorizationVoided" not in stores["accounting"].kinds(oid)

from app.choreography_handlers import HANDLERS


def run(flags=None, pause_delivery=False):
    stores = {role: MemoryStore(role) for role in HANDLERS}
    oid = create_order(stores["order"], order_payload(**(flags or {})))["order_id"]
    queue = list(stores["order"].integration)
    trace = []
    while queue:
        assert len(trace) < 20, "Unexpected choreography cycle"
        event = queue.pop(0)
        trace.append(event["type"])
        for role, handler in HANDLERS.items():
            if event["type"] not in handler.subscriptions:
                continue
            if pause_delivery and role == "delivery":
                return stores, oid, trace, event
            store = stores[role]
            start = len(store.integration)
            assert handle_delivery(store, role, event)
            assert not handle_delivery(store, role, event)
            assert not store.outbox, "Choreography must emit only integration events"
            queue.extend(store.integration[start:])
    return stores, oid, trace, None


@pytest.mark.parametrize("flags,expected", [
    ({}, ["order.created", "accounting.validated", "kitchen.created", "accounting.authorized", "kitchen.approved", "order.approved", "delivery.created"]),
    ({"reject_account": True}, ["order.created", "accounting.invalid", "order.cancelled"]),
    ({"reject_kitchen": True}, ["order.created", "accounting.validated", "kitchen.creation_failed", "order.cancelled"]),
    ({"reject_payment": True}, ["order.created", "accounting.validated", "kitchen.created", "accounting.declined", "kitchen.rejected", "order.cancelled"]),
])
def test_decentralized_event_workflow(flags, expected):
    stores, oid, trace, _ = run(flags)
    assert trace == ["integration." + event for event in expected]
    assert set(stores) == {"order", "accounting", "kitchen", "delivery"}
    assert all(not store.outbox for store in stores.values())


def test_post_pivot_delivery_recovery_does_not_repeat_business_effects():
    stores, oid, _, event = run(pause_delivery=True)
    assert stores["order"].state(oid)["status"] == "APPROVED"
    assert stores["accounting"].state(oid)["status"] == "AUTHORIZED"
    assert not stores["delivery"].state(oid)["exists"]
    delivery = stores["delivery"]
    assert handle_delivery(delivery, "delivery", event)
    assert not handle_delivery(delivery, "delivery", event)
    assert delivery.kinds(oid) == ["DeliveryCreated"]
    assert not delivery.outbox
    before = {role: list(store.histories[oid]) for role, store in stores.items() if role != "delivery"}
    for cmd in (StartDelivery(oid), CompleteDelivery(oid)):
        delivery.execute(role="delivery", aggregate_type="Delivery", aggregate_id=oid, message_id=None,
                         decide=lambda state: process(cmd, state))
    assert delivery.kinds(oid) == ["DeliveryCreated", "DeliveryStarted", "DeliveryCompleted"]
    assert all(stores[role].histories[oid] == history for role, history in before.items())


def test_routing_covers_all_workflow_events_and_terminal_facts():
    from app.domain import INTEGRATION_EVENTS
    bindings = {event for handler in HANDLERS.values() for event in handler.subscriptions}
    assert bindings <= set(INTEGRATION_EVENTS.values())
    assert "integration.order.approved" in HANDLERS["delivery"].subscriptions
    assert all(not event.startswith("command.") for event in bindings)
    assert "integration.delivery.completed" not in bindings  # autonomous terminal event
