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

from app.domain import message
from app.orchestrator.application import advance_saga
from app.saga_handlers import HANDLERS


def destination(kind):
    if kind == "order.created" or kind.startswith("reply."):
        return "orchestrator"
    return {"order": "order", "account": "accounting", "kitchen": "kitchen", "delivery": "delivery"}[kind.split(".")[1]]


def run(flags=None, pause_delivery=False):
    stores = {role: MemoryStore(role) for role in HANDLERS}
    oid = create_order(stores["order"], order_payload(**(flags or {})))["order_id"]
    queue = list(stores["order"].outbox)
    trace = []
    while queue:
        assert len(trace) < 30, "Unexpected Saga command cycle"
        envelope = queue.pop(0)
        kind = envelope["type"]
        role = destination(kind)
        if pause_delivery and role == "delivery":
            return stores, oid, trace, envelope
        trace.append(kind)
        store = stores[role]
        start = len(store.outbox)
        assert handle_delivery(store, role, envelope)
        assert not handle_delivery(store, role, envelope), "duplicate inbox message was processed twice"
        queue.extend(store.outbox[start:])
    return stores, oid, trace, None


@pytest.mark.parametrize("flags,commands,final,pivot", [
    ({}, ["validate", "create", "authorize", "approve", "approve", "create"], "COMPLETED", True),
    ({"reject_account": True}, ["validate", "cancel"], "COMPENSATED", False),
    ({"reject_kitchen": True}, ["validate", "create", "cancel"], "COMPENSATED", False),
    ({"reject_payment": True}, ["validate", "create", "authorize", "reject", "cancel"], "COMPENSATED", False),
])
def test_saga_commands_follow_the_pivot(flags, commands, final, pivot):
    stores, oid, trace, _ = run(flags)
    assert [k.rsplit(".",1)[-1] for k in trace if k.startswith("command.")] == commands
    saga = stores["orchestrator"].state(f"saga:{oid}")
    assert saga["status"] == final and saga["pivot_passed"] is pivot
    assert saga["step"] == "DONE"
    if pivot:
        assert stores["orchestrator"].kinds(f"saga:{oid}")[-1] == "SagaCompleted"
        assert saga["version"] == 14
    assert len({type(h) for h in HANDLERS.values()}) == 5


def test_post_pivot_recovery_and_autonomous_delivery():
    stores, oid, trace, command = run(pause_delivery=True)
    orch = stores["orchestrator"]
    saga_id = f"saga:{oid}"
    waiting = orch.state(saga_id)
    assert waiting["status"] == "RUNNING" and waiting["step"] == "CREATING_DELIVERY"
    assert waiting["pivot_passed"] is True
    assert stores["order"].state(oid)["status"] == "APPROVED"
    assert not stores["delivery"].state(oid)["exists"]
    # Unexpected delayed pre-pivot reply cannot move a post-pivot Saga backwards.
    assert advance_saga(message("reply.account.declined", oid, {}), waiting).events == []
    delivery = stores["delivery"]
    assert handle_delivery(delivery, "delivery", command)
    assert not handle_delivery(delivery, "delivery", command)
    reply = delivery.outbox[-1]
    assert handle_delivery(orch, "orchestrator", reply)
    assert not handle_delivery(orch, "orchestrator", reply)
    assert orch.state(saga_id)["status"] == "COMPLETED"
    before = list(orch.histories[saga_id])
    for cmd in (StartDelivery(oid), CompleteDelivery(oid)):
        delivery.execute(role="delivery", aggregate_type="Delivery", aggregate_id=oid, message_id=None,
                         decide=lambda state: process(cmd, state))
    assert delivery.kinds(oid) == ["DeliveryCreated", "DeliveryStarted", "DeliveryCompleted"]
    assert before == orch.histories[saga_id]


def test_default_reply_outbox_and_replay(monkeypatch):
    monkeypatch.delenv("SAGA_REPLY_MODE", raising=False)
    store = MemoryStore("accounting")
    cmd = message("command.account.validate", "o1", {"total": 20})
    assert handle_delivery(store, "accounting", cmd)
    assert store.kinds("o1") == ["AccountValidated"]
    assert [msg["type"] for msg in store.outbox] == ["reply.account.validated"]
    assert not handle_delivery(store, "accounting", cmd)
    assert store.state("o1")["status"] == "VALIDATED"
    again = message("command.account.validate", "o1", {"total": 20}, seed="distinct-request")
    assert handle_delivery(store, "accounting", again)
    assert store.kinds("o1") == ["AccountValidated"]
    assert len(store.outbox) == 2


def test_pseudo_reply_mode_persists_intent_for_noop_and_ignores_duplicate(monkeypatch):
    monkeypatch.setenv("SAGA_REPLY_MODE", "pseudo-event")
    store = MemoryStore("accounting")
    cmd = message("command.account.validate", "o1", {"total": 20})
    assert handle_delivery(store, "accounting", cmd)
    assert not handle_delivery(store, "accounting", cmd)
    assert store.kinds("o1") == ["AccountValidated", "SagaReplyRequestedEvent"]
    again = message("command.account.validate", "o1", {"total": 20}, seed="new-request")
    assert handle_delivery(store, "accounting", again)
    assert store.kinds("o1") == ["AccountValidated", "SagaReplyRequestedEvent", "SagaReplyRequestedEvent"]
    assert store.state("o1")["status"] == "VALIDATED"
    assert store.state("o1")["version"] == 3
    assert not store.outbox
    for event, original in zip(store.histories["o1"][1:], [cmd, again]):
        assert event["data"]["causation_message_id"] == original["message_id"]
        assert event["data"]["reply"]["type"] == "reply.account.validated"
    assert len(store.integration) == 1


def test_invalid_reply_mode_is_rejected():
    from app.shared.application import AggregateApplicationService
    with pytest.raises(ValueError, match="Unknown SAGA_REPLY_MODE"):
        AggregateApplicationService(MemoryStore("accounting"), "accounting", "AccountAuthorization", reply_mode="bad")
