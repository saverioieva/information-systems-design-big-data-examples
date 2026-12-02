"""Exercise the actual library (in-memory, no broker)."""
from uuid import uuid4
import pytest
pytest.importorskip("eventsourcing")
from app.shared.es_model import LabAggregate, LabApplication, originator_id


def test_library_replay_and_snapshot():
    oid = str(uuid4())
    app = LabApplication(env={"PERSISTENCE_MODULE": "eventsourcing.popo"})
    try:
        aggregate = LabAggregate.first(oid, "Delivery", "delivery", "DeliveryCreated", {"order_id": oid})
        aggregate.append("DeliveryStarted", {"order_id": oid})
        app.save(aggregate)
        assert aggregate.id == originator_id(oid)
        assert app.repository.get(aggregate.id).state["status"] == "STARTED"
        assert [s.originator_version for s in app.snapshots.get(aggregate.id)] == [2]
        aggregate.append("DeliveryCompleted", {"order_id": oid})
        app.save(aggregate)
        restored = app.repository.get(aggregate.id)
        assert restored.version == 3 and restored.state["status"] == "COMPLETED"
        assert restored.state["event_id"] == aggregate.state["event_id"]
        assert [e.event_type for e in app.events.get(aggregate.id)] == ["DeliveryCreated", "DeliveryStarted", "DeliveryCompleted"]
    finally:
        app.close()


def test_previous_module_topics_resolve():
    from eventsourcing.utils import resolve_topic
    assert resolve_topic("lab.es_model:LabAggregate") is LabAggregate
    assert resolve_topic("lab.es_model:LabAggregate.Created") is LabAggregate.Created
    assert resolve_topic("lab.es_model:LabAggregate.Changed") is LabAggregate.Changed


def test_previous_projection_snapshot_topic_resolves():
    from eventsourcing.utils import resolve_topic
    from app.query.projection_snapshot import SourceProjection
    assert resolve_topic("lab.projection_snapshot:SourceProjection") is SourceProjection


def test_creation_token_survives_order_updates_and_snapshot():
    oid = str(uuid4())
    app = LabApplication(env={"PERSISTENCE_MODULE": "eventsourcing.popo"})
    try:
        aggregate = LabAggregate.first(oid, "Order", "order", "OrderCreated", {
            "order_id": oid, "consumer_id": "c", "restaurant_id": "r", "total": 18})
        token = aggregate.state["event_id"]
        assert aggregate.state["saga_token"] == token
        aggregate.append("OrderApproved", {"order_id": oid})
        app.save(aggregate)
        state = app.repository.get(aggregate.id).state
        assert state["saga_token"] == token and state["event_id"] != token
    finally:
        app.close()
