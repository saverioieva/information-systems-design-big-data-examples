"""MongoDB projection tests: run in the lab image with mongomock installed."""
from __future__ import annotations

import mongomock

from app.query.read_model import QueryStore


def event(kind, source, version, **data):
    return {"type": kind, "source": source, "version": version,
            "message_id": f"{source}-{version}", "order_id": "o-1", "data": data}


def store():
    return QueryStore(client=mongomock.MongoClient())


def test_projection_is_one_document_with_checkpoints_and_idempotency():
    db = store()
    created = event("integration.order.created", "order", 1, consumer_id="c1",
                    restaurant_id="r1", total=18.0)
    assert db.project(created) is True
    assert db.project(created) is False
    assert db.project(event("integration.accounting.validated", "accounting", 1)) is True
    assert db.project(event("integration.accounting.authorized", "accounting", 2)) is True
    assert db.project(event("integration.kitchen.created", "kitchen", 1)) is True
    assert db.project(event("integration.kitchen.approved", "kitchen", 2)) is True
    assert db.project(event("integration.order.approved", "order", 2)) is True
    doc = db.orders.find_one({"_id": "o-1"})
    assert doc["order_status"] == "APPROVED"
    assert doc["payment_status"] == "AUTHORIZED"
    assert doc["kitchen_status"] == "APPROVED"
    assert doc["source_versions"] == {"order": 2, "accounting": 2, "kitchen": 2}
    assert "timeline" not in doc
    assert set(doc["processed_message_ids"]) == {"order-1", "order-2", "accounting-1", "accounting-2", "kitchen-1", "kitchen-2"}
    assert doc["revision"] == 6
    assert db.orders.count_documents({}) == 1
    assert db.stats()["orders"] == 1
    assert db.stats()["processed_messages"] == 6


def test_late_old_record_cannot_overwrite_new_status():
    db = store()
    assert db.project(event("integration.order.approved", "order", 2))
    assert db.project(event("integration.order.created", "order", 1,
                                consumer_id="c", restaurant_id="r", total=1))
    assert db.find_order("o-1")["order_status"] == "APPROVED"
    assert db.find_order("o-1")["consumer_id"] == "c"
    doc = db.orders.find_one({"_id": "o-1"})
    assert doc["source_versions"] == {"order": 2}
    assert set(doc["processed_message_ids"]) == {"order-1", "order-2"}
    assert doc["revision"] == 2
    assert "timeline" not in doc
    assert not db.project(event("integration.order.created", "order", 1,
                                consumer_id="c", restaurant_id="r", total=1))
    assert db.stats()["processed_messages"] == 2


def test_reset_erases_derived_projection_only():
    db = store()
    db.project(event("integration.kitchen.rejected", "kitchen", 1))
    assert db.stats()["orders"] == 1
    db.reset()
    assert db.find_order("o-1") is None
    assert db.stats() == {"orders": 0, "processed_messages": 0}


def test_delivery_projection_handles_duplicates_and_old_versions():
    db = store()
    db.project(event("integration.delivery.completed", "delivery", 3))
    db.project(event("integration.delivery.created", "delivery", 1))
    db.project(event("integration.delivery.started", "delivery", 2))
    assert not db.project(event("integration.delivery.completed", "delivery", 3))
    assert db.find_order("o-1")["delivery_status"] == "COMPLETED"
    doc = db.orders.find_one({"_id": "o-1"})
    assert doc["source_versions"]["delivery"] == 3
    assert doc["revision"] == 3
    assert "timeline" not in doc


def test_exact_event_token_and_snapshot_restore():
    import pytest
    from app.query.projection_rules import ProjectionNotReady
    db = store()
    created = event("integration.order.created", "order", 1, consumer_id="c", restaurant_id="r", total=18)
    with pytest.raises(ProjectionNotReady):
        db.find_order("o-1", event_id="order-1")
    db.project(created)
    assert db.find_order("o-1", event_id="order-1")["order_status"] == "PENDING"
    with pytest.raises(ProjectionNotReady):
        db.find_order("o-1", event_id="order-2")
    checkpoint = db.save_checkpoint("orders.integration", {"0": 1})
    approved = event("integration.order.approved", "order", 2)
    db.project(approved)
    assert db.find_order("o-1", event_id="order-2")["order_status"] == "APPROVED"
    assert db.restore_checkpoint(checkpoint) == 1
    assert db.find_order("o-1", event_id="order-1")["order_status"] == "PENDING"
    with pytest.raises(ProjectionNotReady):
        db.find_order("o-1", event_id="order-2")
    assert not db.project(created)  # overlapping Kafka tail must be safe
    assert db.project(approved)
    assert db.find_order("o-1", event_id="order-2")["order_status"] == "APPROVED"
    assert "timeline" not in db.orders.find_one({"_id": "o-1"})
