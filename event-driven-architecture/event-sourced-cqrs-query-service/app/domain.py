"""Domain composition: dispatch to independent aggregate owners; no business rules here."""
from __future__ import annotations
from typing import Any
from app.shared.contracts import stable_id, Decision, message, INTEGRATION_EVENTS, integration_message
from app.order import domain as order_domain
from app.order.domain import CreateOrder, ApproveOrder, CancelOrder
from app.accounting import domain as accounting_domain
from app.accounting.domain import ValidateAccount, AuthorizeAccount
from app.kitchen import domain as kitchen_domain
from app.kitchen.domain import CreateTicket, ApproveTicket, RejectTicket
from app.delivery import domain as delivery_domain
from app.delivery.domain import CreateDelivery, StartDelivery, CompleteDelivery
from app.orchestrator import domain as orchestrator_domain

DomainCommand = (CreateOrder | ValidateAccount | AuthorizeAccount |
                 CreateTicket | ApproveTicket | RejectTicket | ApproveOrder | CancelOrder |
                 CreateDelivery | StartDelivery | CompleteDelivery)

_REDUCERS = {
    "order": order_domain.apply_event,
    "accounting": accounting_domain.apply_event,
    "kitchen": kitchen_domain.apply_event,
    "delivery": delivery_domain.apply_event,
    "orchestrator": orchestrator_domain.apply_event,
}
_COMMAND_PROCESSORS = {
    CreateOrder: order_domain.process,
    ApproveOrder: order_domain.process,
    CancelOrder: order_domain.process,
    ValidateAccount: accounting_domain.process,
    AuthorizeAccount: accounting_domain.process,
    CreateTicket: kitchen_domain.process,
    ApproveTicket: kitchen_domain.process,
    RejectTicket: kitchen_domain.process,
    CreateDelivery: delivery_domain.process,
    StartDelivery: delivery_domain.process,
    CompleteDelivery: delivery_domain.process,
}

def apply(role: str, state: dict[str, Any], record: dict[str, Any]) -> dict[str, Any]:
    """Apply a past event deterministically (no I/O, no business commands)."""
    state = dict(state)
    kind = record["type"]
    data = record["data"]
    state["exists"] = True
    state["version"] = int(record["version"])
    if kind == "SagaReplyRequestedEvent":
        return state  # technical reply intent, not a business transition
    reducer = _REDUCERS.get(role)
    return reducer(state, kind, data) if reducer else state

def evolve(role: str, history: list[dict[str, Any]]) -> dict[str, Any]:
    """Replay one Aggregate stream with the same apply() used for new events."""
    state: dict[str, Any] = {"exists": False, "version": 0}
    for record in history:
        state = apply(role, state, record)
        if "event_id" in record:
            state["event_id"] = record["event_id"]
            if role == "order" and record["type"] == "OrderCreated":
                state["saga_token"] = record["event_id"]
    return state

def process(command: DomainCommand, state: dict[str, Any]) -> Decision:
    for command_type, processor in _COMMAND_PROCESSORS.items():
        if isinstance(command, command_type):
            return processor(command, state)
    raise TypeError(f"Unknown aggregate command: {type(command).__name__}")
