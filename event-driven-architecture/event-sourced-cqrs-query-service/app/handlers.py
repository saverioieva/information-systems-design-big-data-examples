"""Inbound integration-message dispatch; business handlers live with each service."""
from __future__ import annotations
from typing import Any, TYPE_CHECKING
from app.order.application import create_order
from app.saga_handlers import HANDLERS
if TYPE_CHECKING:
    from app.shared.storage import EventStore

def handle_delivery(store: EventStore, role: str, msg: dict[str, Any]) -> bool:
    if not all(field in msg for field in ("message_id", "order_id", "type")):
        raise ValueError("Invalid Saga message envelope")
    try:
        handler = HANDLERS[role]
    except KeyError as exc:
        raise ValueError(f"Unknown service role: {role}") from exc
    return handler.handle(store, msg)
