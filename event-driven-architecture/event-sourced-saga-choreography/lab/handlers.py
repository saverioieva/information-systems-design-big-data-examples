"""HTTP entry and inbound integration-event dispatch (no orchestration)."""
from __future__ import annotations
from typing import Any, TYPE_CHECKING
from uuid import uuid4
from lab.application import AggregateApplicationService
from lab.domain import CreateOrder
from lab.choreography_handlers import HANDLERS
if TYPE_CHECKING:
    from lab.storage import EventStore


def create_order(store: EventStore, payload: dict[str, Any]) -> dict[str, Any]:
    oid = str(uuid4())
    items = payload["items"]
    if not items or any(x["quantity"] <= 0 or x["price"] <= 0 for x in items):
        raise ValueError("The order needs positive-quantity, positive-price items")
    total = round(sum(float(x["price"]) * int(x["quantity"]) for x in items), 2)
    command = CreateOrder(oid, payload["consumer_id"], payload["restaurant_id"],
                          items, total, bool(payload.get("reject_kitchen", False)),
                          bool(payload.get("reject_account", False)), bool(payload.get("reject_payment", False)))
    state, _ = AggregateApplicationService(store, "order", "Order").execute(command)
    # storage.py creates integration.order.created from OrderCreated automatically,
    # and commits it to the same local Outbox transaction as the event.
    return state


def handle_delivery(store: EventStore, role: str, event: dict[str, Any]) -> bool:
    if not all(field in event for field in ("message_id", "order_id", "type", "data")):
        raise ValueError("Invalid integration event envelope")
    if role not in HANDLERS:
        raise ValueError(f"Unknown participant: {role}")
    return HANDLERS[role].handle(store, event)
