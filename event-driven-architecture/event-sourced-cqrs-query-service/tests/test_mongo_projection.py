"""Real replica-set integration tests: make test-mongo."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from pymongo import MongoClient

from app.query.read_model import QueryStore


def event(kind, source, version, **data):
    return {"type": kind, "source": source, "version": version,
            "message_id": f"{source}-{version}", "order_id": "o-1", "data": data}


@pytest.fixture
def db():
    uri = os.getenv("TEST_MONGODB_URI")
    if not uri:
        pytest.skip("Run make test-mongo against the lab replica set")
    client = MongoClient(uri, serverSelectionTimeoutMS=5000, tz_aware=True)
    name = f"test_projection_{uuid4().hex}"
    try:
        store = QueryStore(client=client, database=name)
        store.ensure_schema()
        yield store
    finally:
        client.drop_database(name)
        client.close()


def test_clean_view_and_separate_metadata_and_snapshots(db):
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
    meta = db.metadata.find_one({"_id": "o-1"})
    assert meta["source_versions"] == {"order": 2, "accounting": 2, "kitchen": 2}
    assert set(doc) == {"_id", "consumer_id", "restaurant_id", "total", "order_status",
                        "payment_status", "kitchen_status", "delivery_status"}
    assert set(meta["processed_message_ids"]) == {"order-1", "order-2", "accounting-1", "accounting-2", "kitchen-1", "kitchen-2"}
    assert meta["revision"] == 6
    assert db.orders.count_documents({}) == 1
    assert db.metadata.count_documents({}) == 1
    assert set(db.snapshots.find_one({"_id": "o-1"})["sources"]) == {"order", "accounting", "kitchen"}
    assert db.stats()["orders"] == 1
    assert db.stats()["processed_messages"] == 6


def test_late_old_record_cannot_overwrite_new_status(db):
    assert db.project(event("integration.order.approved", "order", 2))
    assert db.project(event("integration.order.created", "order", 1,
                                consumer_id="c", restaurant_id="r", total=1))
    assert db.find_order("o-1")["order_status"] == "APPROVED"
    assert db.find_order("o-1")["consumer_id"] == "c"
    doc = db.orders.find_one({"_id": "o-1"})
    meta = db.metadata.find_one({"_id": "o-1"})
    assert meta["source_versions"] == {"order": 2}
    assert set(meta["processed_message_ids"]) == {"order-1", "order-2"}
    assert meta["revision"] == 2
    assert set(doc) == {"_id", "consumer_id", "restaurant_id", "total", "order_status",
                        "payment_status", "kitchen_status", "delivery_status"}
    assert not db.project(event("integration.order.created", "order", 1,
                                consumer_id="c", restaurant_id="r", total=1))
    assert db.stats()["processed_messages"] == 2


def test_reset_erases_derived_projection_only(db):
    db.project(event("integration.kitchen.rejected", "kitchen", 1))
    assert db.stats()["orders"] == 1
    db.reset()
    assert db.find_order("o-1") is None
    assert db.stats() == {"orders": 0, "processed_messages": 0}
    assert db.snapshots.count_documents({}) == db.metadata.count_documents({}) == 0


def test_delivery_projection_handles_duplicates_and_old_versions(db):
    db.project(event("integration.delivery.completed", "delivery", 3))
    db.project(event("integration.delivery.created", "delivery", 1))
    db.project(event("integration.delivery.started", "delivery", 2))
    assert not db.project(event("integration.delivery.completed", "delivery", 3))
    assert db.find_order("o-1")["delivery_status"] == "COMPLETED"
    doc = db.orders.find_one({"_id": "o-1"})
    meta = db.metadata.find_one({"_id": "o-1"})
    assert meta["source_versions"]["delivery"] == 3
    assert meta["revision"] == 3
    assert set(doc) == {"_id", "consumer_id", "restaurant_id", "total", "order_status",
                        "payment_status", "kitchen_status", "delivery_status"}


def test_exact_event_token_and_snapshot_restore(db):
    from app.query.projection_rules import ProjectionNotReady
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


def test_periodic_snapshot_and_checkpoint_include_tail(db):
    from app.query.projection_snapshot import load_snapshot
    for version, status in enumerate(("created", "started", "completed"), 1):
        assert db.project(event(f"integration.delivery.{status}", "delivery", version))
    encoded = db.snapshots.find_one({"_id": "o-1"})["sources"]["delivery"]
    assert load_snapshot(encoded).source_version == 2
    meta = db.metadata.find_one({"_id": "o-1"})
    assert len(meta["pending_observations"]["delivery"]) == 1
    assert db.find_order("o-1", event_id="delivery-3")["delivery_status"] == "COMPLETED"
    checkpoint = db.save_checkpoint("orders.integration", {"0": 3})
    db.restore_checkpoint(checkpoint)
    assert db.find_order("o-1", event_id="delivery-3")["delivery_status"] == "COMPLETED"
    encoded = db.snapshots.find_one({"_id": "o-1"})["sources"]["delivery"]
    assert load_snapshot(encoded).source_version == 3
    assert db.metadata.find_one({"_id": "o-1"})["pending_observations"] == {}


def test_transaction_rolls_back_all_three_live_collections(db, monkeypatch):
    collection_type = type(db.snapshots)
    original = collection_type.replace_one
    def fail(collection, *args, **kwargs):
        if collection.name == "aggregate_snapshots":
            raise RuntimeError("Injected snapshot failure")
        return original(collection, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(collection_type, "replace_one", fail)
        with pytest.raises(RuntimeError, match="Injected snapshot failure"):
            db.project(event("integration.delivery.created", "delivery", 1))
    assert db.orders.count_documents({}) == 0
    assert db.metadata.count_documents({}) == 0
    assert db.snapshots.count_documents({}) == 0
    assert db.project(event("integration.delivery.created", "delivery", 1))



@pytest.mark.parametrize("status,last_kind,last_source,last_version", [
    ("COMPLETED", "integration.delivery.created", "delivery", 1),
    ("COMPENSATED", "integration.order.cancelled", "order", 2),
])
def test_saga_token_checked_with_view_and_restored_checkpoint(db, status, last_kind, last_source, last_version):
    from app.query.projection_rules import ProjectionNotReady
    token = "order-1"
    with pytest.raises(ProjectionNotReady) as exc:
        db.find_order("o-1", saga_token=token)
    assert exc.value.saga_outcome_pending
    db.project(event("integration.order.created", "order", 1, consumer_id="c", restaurant_id="r", total=18))
    assert db.find_order("o-1", event_id=token)["order_status"] == "PENDING"
    with pytest.raises(ProjectionNotReady) as exc:
        db.find_order("o-1", saga_token=token)
    assert exc.value.saga_outcome_pending
    # The terminal marker can arrive before the last business event.
    last_id = f"{last_source}-{last_version}"
    marker = {"type": "integration.saga." + status.lower(), "source": "saga",
              "message_id": "terminal", "order_id": "o-1", "data": {
                  "saga_token": token, "status": status, "required_event_ids": [token, last_id]}}
    assert db.project(marker)
    assert not db.project(marker)
    with pytest.raises(ProjectionNotReady) as exc:
        db.find_order("o-1", saga_token=token)
    assert not exc.value.saga_outcome_pending
    assert exc.value.missing_event_ids == [last_id]
    checkpoint = db.save_checkpoint("orders.integration", {"0": 2})
    last = event(last_kind, last_source, last_version)
    db.project(last)
    assert db.find_order("o-1", event_id=token, saga_token=token)
    db.restore_checkpoint(checkpoint)
    with pytest.raises(ProjectionNotReady) as exc:
        db.find_order("o-1", saga_token=token)
    assert exc.value.missing_event_ids == [last_id]
    db.project(last)
    assert db.find_order("o-1", saga_token=token)
    with pytest.raises(ProjectionNotReady) as exc:
        db.find_order("different-order", saga_token=token)
    assert exc.value.saga_outcome_pending


def test_terminal_marker_before_any_business_event(db):
    from app.query.projection_rules import ProjectionNotReady
    marker = {"type": "integration.saga.compensated", "source": "saga", "message_id": "terminal",
              "order_id": "o-1", "data": {"saga_token": "order-1", "status": "COMPENSATED",
                  "required_event_ids": ["order-1", "order-2"]}}
    assert db.project(marker)
    assert db.find_order("o-1") is None
    with pytest.raises(ProjectionNotReady) as exc:
        db.find_order("o-1", saga_token="order-1")
    assert exc.value.missing_event_ids == ["order-1", "order-2"]
    checkpoint = db.save_checkpoint("orders.integration", {"0": 1})
    db.restore_checkpoint(checkpoint)
    assert db.find_order("o-1") is None
    db.project(event("integration.order.cancelled", "order", 2))
    db.project(event("integration.order.created", "order", 1, consumer_id="c", restaurant_id="r", total=18))
    view = db.find_order("o-1", saga_token="order-1")
    assert view["order_status"] == "CANCELLED" and view["consumer_id"] == "c"
