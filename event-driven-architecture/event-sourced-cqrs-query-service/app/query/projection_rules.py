"""Pure mapping from immutable integration events to query-optimized columns."""
from __future__ import annotations

from typing import Any


def changes_for(kind: str, data: dict[str, Any]) -> dict[str, Any]:
    if kind == "integration.order.created":
        return {"consumer_id": data["consumer_id"], "restaurant_id": data["restaurant_id"],
                "total": data["total"], "order_status": "PENDING"}
    if kind == "integration.order.approved":
        return {"order_status": "APPROVED"}
    if kind == "integration.order.cancelled":
        return {"order_status": "CANCELLED"}
    if kind == "integration.accounting.validated":
        return {"payment_status": "VALIDATED"}
    if kind == "integration.accounting.invalid":
        return {"payment_status": "INVALID"}
    if kind == "integration.accounting.declined":
        return {"payment_status": "DECLINED"}
    if kind == "integration.accounting.authorized":
        return {"payment_status": "AUTHORIZED"}
    if kind == "integration.accounting.voided":
        return {"payment_status": "VOIDED"}
    if kind == "integration.kitchen.created":
        return {"kitchen_status": "CREATED"}
    if kind == "integration.kitchen.creation_failed":
        return {"kitchen_status": "REJECTED"}
    if kind == "integration.kitchen.approved":
        return {"kitchen_status": "APPROVED"}
    if kind == "integration.kitchen.rejected":
        return {"kitchen_status": "REJECTED"}
    if kind == "integration.delivery.created":
        return {"delivery_status": "CREATED"}
    if kind == "integration.delivery.started":
        return {"delivery_status": "STARTED"}
    if kind == "integration.delivery.completed":
        return {"delivery_status": "COMPLETED"}
    raise ValueError(f"Unsupported integration event: {kind}")


class ProjectionNotReady(Exception):
    """The requested consistency boundary is not yet visible in this view."""

    def __init__(self, event_id=None, *, missing_event_ids=None, saga_outcome_pending=False):
        self.missing_event_ids = list(missing_event_ids if missing_event_ids is not None
                                      else ([event_id] if event_id is not None else []))
        self.saga_outcome_pending = saga_outcome_pending
        super().__init__("Saga outcome not yet observed" if saga_outcome_pending else
                         "Projection has not incorporated: " + ", ".join(self.missing_event_ids))


def require_events(processed_ids, event_id=None, saga_token=None, saga_outcome=None):
    """Require the exact event and/or the terminal outcome plus its full event set."""
    required = [event_id] if event_id is not None else []
    pending = saga_token is not None and (not saga_outcome or saga_outcome["saga_token"] != saga_token)
    if saga_token is not None and not pending:
        required.extend(saga_outcome["required_event_ids"])
    seen = set(processed_ids)
    missing = [eid for eid in dict.fromkeys(required) if eid not in seen]
    if pending or missing:
        raise ProjectionNotReady(missing_event_ids=missing, saga_outcome_pending=pending)
