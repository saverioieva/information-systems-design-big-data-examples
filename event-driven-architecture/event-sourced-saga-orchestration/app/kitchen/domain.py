"""Kitchen owns its commands and event application rules."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from app.shared.contracts import Decision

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

def apply_event(state: dict[str, Any], kind: str, data: dict[str, Any]) -> dict[str, Any]:
    if kind in ("TicketCreated", "TicketCreationFailed"):
        state.update(order_id=data["order_id"], restaurant_id=data["restaurant_id"],
                     status="CREATED" if kind == "TicketCreated" else "REJECTED",
                     creation_failed=(kind == "TicketCreationFailed"))
    elif kind == "TicketApproved":
        state["status"] = "APPROVED"
    elif kind == "TicketRejected":
        state.update(order_id=data["order_id"], status="REJECTED")
    return state


def process(command, state: dict[str, Any]) -> Decision:
    result = Decision()
    oid = command.order_id
    if isinstance(command, CreateTicket):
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
    else:
        raise TypeError(f"Unknown aggregate command: {type(command).__name__}")
    return result
