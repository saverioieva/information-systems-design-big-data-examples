"""Technical message contracts and the common decision envelope."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid5

NAMESPACE = UUID("0b504518-3e99-4717-a327-7bb655110099")

def stable_id(*parts: str) -> str:
    return str(uuid5(NAMESPACE, ":".join(parts)))

@dataclass
class Decision:
    events: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)

def message(kind: str, order_id: str, data: dict[str, Any], *, saga_id: str = "", seed: str = "") -> dict[str, Any]:
    return {
        "message_id": stable_id("message", order_id, kind, seed or saga_id),
        "type": kind,
        "order_id": order_id,
        "saga_id": saga_id,
        "data": data,
    }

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
