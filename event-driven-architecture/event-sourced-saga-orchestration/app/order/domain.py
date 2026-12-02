"""Order owns its commands and event application rules."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from app.shared.contracts import Decision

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
class ApproveOrder:
    order_id: str

@dataclass(frozen=True)
class CancelOrder:
    order_id: str

def apply_event(state: dict[str, Any], kind: str, data: dict[str, Any]) -> dict[str, Any]:
    if kind == "OrderCreated":
        state.update(order_id=data["order_id"], consumer_id=data["consumer_id"],
                     restaurant_id=data["restaurant_id"], total=data["total"],
                     items=data.get("items", []), status="PENDING")
    elif kind == "OrderApproved":
        state["status"] = "APPROVED"
    elif kind == "OrderCancelled":
        state["status"] = "CANCELLED"
    return state


def process(command, state: dict[str, Any]) -> Decision:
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
    else:
        raise TypeError(f"Unknown aggregate command: {type(command).__name__}")
    return result
