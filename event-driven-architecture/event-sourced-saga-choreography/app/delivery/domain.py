"""Delivery owns its commands and event application rules."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from app.shared.contracts import Decision

@dataclass(frozen=True)
class CreateDelivery:
    order_id: str

@dataclass(frozen=True)
class StartDelivery:
    order_id: str

@dataclass(frozen=True)
class CompleteDelivery:
    order_id: str

def apply_event(state: dict[str, Any], kind: str, data: dict[str, Any]) -> dict[str, Any]:
    if kind == "DeliveryCreated":
        state.update(order_id=data["order_id"], status="CREATED")
    elif kind == "DeliveryStarted":
        state["status"] = "STARTED"
    elif kind == "DeliveryCompleted":
        state["status"] = "COMPLETED"
    return state


def process(command, state: dict[str, Any]) -> Decision:
    result = Decision()
    oid = command.order_id
    if isinstance(command, CreateDelivery):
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
