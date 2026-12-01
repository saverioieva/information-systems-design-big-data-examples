"""Pure business decisions and event application for independent aggregates.

The eventsourcing adapter invokes apply() when native Aggregate events mutate
state. The pure evolve() helper remains useful for business-rule unit tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid5


NAMESPACE = UUID("0b504518-3e99-4717-a327-7bb655110099")


def stable_id(*parts: str) -> str:
    return str(uuid5(NAMESPACE, ":".join(parts)))


def message(kind: str, order_id: str, data: dict[str, Any], *, saga_id: str = "", seed: str = "") -> dict[str, Any]:
    return {
        "message_id": stable_id("message", order_id, kind, seed or saga_id),
        "type": kind,
        "order_id": order_id,
        "saga_id": saga_id,
        "data": data,
    }


@dataclass
class Decision:
    events: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)


def apply(role: str, state: dict[str, Any], record: dict[str, Any]) -> dict[str, Any]:
    """Apply a past event deterministically (no I/O, no business commands)."""
    state = dict(state)
    kind = record["type"]
    data = record["data"]
    state["exists"] = True
    state["version"] = int(record["version"])
    if kind == "SagaReplyRequestedEvent":
        return state  # technical reply intent, not a business transition
    if role == "order":
        if kind == "OrderCreated":
            state.update(order_id=data["order_id"], consumer_id=data["consumer_id"],
                         restaurant_id=data["restaurant_id"], total=data["total"],
                         items=data.get("items", []), status="PENDING")
        elif kind == "OrderApproved":
            state["status"] = "APPROVED"
        elif kind == "OrderCancelled":
            state["status"] = "CANCELLED"
    elif role == "accounting":
        if kind in ("AccountValidated", "AccountValidationFailed"):
            state.update(order_id=data["order_id"], status="VALIDATED" if kind == "AccountValidated" else "INVALID")
        elif kind == "AccountAuthorizationFailed":
            state["status"] = "DECLINED"
        elif kind == "AccountAuthorized":
            state.update(order_id=data["order_id"], authorized_amount=data["amount"], status="AUTHORIZED")
        elif kind == "AuthorizationVoided":
            state["status"] = "VOIDED"
    elif role == "kitchen":
        if kind in ("TicketCreated", "TicketCreationFailed"):
            state.update(order_id=data["order_id"], restaurant_id=data["restaurant_id"],
                         status="CREATED" if kind == "TicketCreated" else "REJECTED",
                         creation_failed=(kind == "TicketCreationFailed"))
        elif kind == "TicketApproved":
            state["status"] = "APPROVED"
        elif kind == "TicketRejected":
            state.update(order_id=data["order_id"], status="REJECTED")
    elif role == "delivery":
        if kind == "DeliveryCreated":
            state.update(order_id=data["order_id"], status="CREATED")
        elif kind == "DeliveryStarted":
            state["status"] = "STARTED"
        elif kind == "DeliveryCompleted":
            state["status"] = "COMPLETED"
    elif role == "orchestrator":
        if kind == "SagaOrchestratorCreated":
            state.update(order_id=data["order_id"], status="RUNNING", step="CREATED",
                         pivot_passed=False, context=data.get("context", {}))
        elif kind == "SagaCommandRequested":
            state["step"] = data["step"]
        elif kind == "SagaReplyReceived":
            state["last_reply"] = data["reply_type"]
            if data["reply_type"] == "reply.account.authorized":
                state["pivot_passed"] = True
        elif kind == "SagaCompleted":
            state.update(status="COMPLETED", step="DONE")
        elif kind == "SagaCompensated":
            state.update(status="COMPENSATED", step="DONE")
    return state


def evolve(role: str, history: list[dict[str, Any]]) -> dict[str, Any]:
    """Replay one Aggregate stream with the same apply() used for new events."""
    state: dict[str, Any] = {"exists": False, "version": 0}
    for record in history:
        state = apply(role, state, record)
    return state


# These are local domain commands, NOT RabbitMQ message envelopes.
# A participant's Saga adapter chooses which command to invoke.
@dataclass(frozen=True)
class CreateOrder:
    order_id: str
    consumer_id: str
    restaurant_id: str
    items: list[dict[str, Any]]
    total: float
    reject: bool = False
    reject_account: bool = False
    reject_payment: bool = False


@dataclass(frozen=True)
class ValidateAccount:
    order_id: str
    context: dict[str, Any]


@dataclass(frozen=True)
class AuthorizeAccount:
    order_id: str
    amount: float
    reject: bool = False


@dataclass(frozen=True)
class CreateTicket:
    order_id: str
    restaurant_id: str
    reject: bool = False
    context: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ApproveTicket:
    order_id: str


@dataclass(frozen=True)
class RejectTicket:
    order_id: str


@dataclass(frozen=True)
class ApproveOrder:
    order_id: str


@dataclass(frozen=True)
class CancelOrder:
    order_id: str


@dataclass(frozen=True)
class CreateDelivery:
    order_id: str


@dataclass(frozen=True)
class StartDelivery:
    order_id: str


@dataclass(frozen=True)
class CompleteDelivery:
    order_id: str


DomainCommand = (CreateOrder | ValidateAccount | AuthorizeAccount |
                 CreateTicket | ApproveTicket | RejectTicket | ApproveOrder | CancelOrder |
                 CreateDelivery | StartDelivery | CompleteDelivery)


def process(command: DomainCommand, state: dict[str, Any]) -> Decision:
    """Aggregate command decision: validate invariants and propose domain events.

    No transport message, reply, Event Store, or I/O is involved. This is the
    explicit process(command) step shown in the lecture slides. apply(event)
    reconstructs state from the persisted events independently of the command.
    """
    result = Decision()
    oid = command.order_id
    if isinstance(command, CreateOrder):
        if state["exists"]:
            raise ValueError("Order already exists")
        if not command.items or any(int(i["quantity"]) <= 0 or float(i["price"]) <= 0
                                    for i in command.items):
            raise ValueError("The order needs positive-quantity, positive-price items")
        result.events.append(("OrderCreated", {
            "order_id": oid, "consumer_id": command.consumer_id,
            "restaurant_id": command.restaurant_id, "items": command.items,
            "total": command.total, "reject": command.reject,
            "reject_account": command.reject_account, "reject_payment": command.reject_payment,
        }))
    elif isinstance(command, ValidateAccount):
        if not state["exists"]:
            data = {key: command.context[key] for key in (
                "consumer_id", "restaurant_id", "total", "reject", "reject_account", "reject_payment"
            ) if key in command.context}
            data["order_id"] = oid
            # Teaching stub: a deterministic validation outcome, not a real account lookup.
            result.events.append(("AccountValidationFailed" if data.get("reject_account") else "AccountValidated", data))
    elif isinstance(command, AuthorizeAccount):
        if command.amount <= 0:
            raise ValueError("Authorization amount must be positive")
        if state.get("status") == "VALIDATED":
            result.events.append(("AccountAuthorizationFailed" if command.reject else "AccountAuthorized",
                                  {"order_id": oid, "amount": command.amount}))
        elif state.get("status") not in ("AUTHORIZED", "DECLINED"):
            raise ValueError("Account must be validated before authorization")
    elif isinstance(command, CreateTicket):
        if not state["exists"]:
            result.events.append(("TicketCreationFailed" if command.reject else "TicketCreated", {
                **{key: command.context[key] for key in ("total", "reject_payment") if key in command.context},
                "order_id": oid, "restaurant_id": command.restaurant_id,
            }))
    elif isinstance(command, ApproveTicket):
        if state.get("status") == "CREATED":
            result.events.append(("TicketApproved", {"order_id": oid}))
        elif state.get("status") != "APPROVED":
            raise ValueError("Ticket must be created before approval")
    elif isinstance(command, RejectTicket):
        if state.get("status") == "CREATED":
            result.events.append(("TicketRejected", {"order_id": oid}))
        elif state.get("status") != "REJECTED":
            raise ValueError("Only a pending ticket may be rejected")
    elif isinstance(command, ApproveOrder):
        if state.get("status") == "PENDING":
            result.events.append(("OrderApproved", {"order_id": oid}))
        elif state.get("status") != "APPROVED":
            raise ValueError("Cannot approve a cancelled order")
    elif isinstance(command, CancelOrder):
        if state.get("status") == "PENDING":
            result.events.append(("OrderCancelled", {"order_id": oid}))
        elif state.get("status") != "CANCELLED":
            raise ValueError("Cannot cancel an approved order")
    elif isinstance(command, CreateDelivery):
        if not state["exists"]:
            result.events.append(("DeliveryCreated", {"order_id": oid}))
    elif isinstance(command, StartDelivery):
        if state.get("status") == "CREATED":
            result.events.append(("DeliveryStarted", {"order_id": oid}))
        elif state.get("status") not in ("STARTED", "COMPLETED"):
            raise ValueError("Delivery is not created")
    elif isinstance(command, CompleteDelivery):
        if state.get("status") == "STARTED":
            result.events.append(("DeliveryCompleted", {"order_id": oid}))
        elif state.get("status") != "COMPLETED":
            raise ValueError("Delivery must be started first")
    else:
        raise TypeError(f"Unknown aggregate command: {type(command).__name__}")
    return result


INTEGRATION_EVENTS = {
    "OrderCreated": "integration.order.created",
    "OrderApproved": "integration.order.approved",
    "OrderCancelled": "integration.order.cancelled",
    "AccountAuthorized": "integration.accounting.authorized",
    "AuthorizationVoided": "integration.accounting.voided",
    "AccountValidated": "integration.accounting.validated",
    "AccountValidationFailed": "integration.accounting.invalid",
    "AccountAuthorizationFailed": "integration.accounting.declined",
    "TicketCreated": "integration.kitchen.created",
    "TicketCreationFailed": "integration.kitchen.creation_failed",
    "TicketApproved": "integration.kitchen.approved",
    "TicketRejected": "integration.kitchen.rejected",
    "DeliveryCreated": "integration.delivery.created",
    "DeliveryStarted": "integration.delivery.started",
    "DeliveryCompleted": "integration.delivery.completed",
}


def integration_message(role: str, event_type: str, order_id: str, version: int,
                        event_id: str, event_data: dict[str, Any]) -> dict[str, Any] | None:
    route = INTEGRATION_EVENTS.get(event_type)
    if route is None:
        return None
    return {"message_id": event_id, "type": route, "order_id": order_id,
            "source": role, "version": version, "data": event_data}
