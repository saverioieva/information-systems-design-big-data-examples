"""Opt-in real PostgreSQL recorder tests; creates a disposable database."""
import os
from uuid import uuid4
import pytest

URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="run make test-postgres with PostgreSQL available")


def test_atomic_recorder_and_duplicate_delivery():
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo
    from eventsourcing.persistence import IntegrityError
    from app.shared.storage import EventStore
    from app.domain import Decision, message
    name = "lab_es_test_" + uuid4().hex
    with psycopg.connect(URL, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        store = EventStore(make_conninfo(URL, dbname=name))
        try:
            store.ensure_schema()
            oid, mid = str(uuid4()), str(uuid4())
            args = dict(role="delivery", aggregate_type="Delivery", aggregate_id=oid, message_id=mid,
                        decide=lambda _: Decision(events=[("DeliveryCreated", {"order_id": oid})]))
            with store.connection() as conn:
                conn.execute("ALTER TABLE labapplication_events ADD CONSTRAINT force_failure CHECK (false) NOT VALID")
            with pytest.raises(IntegrityError):
                store.execute(**args)
            with store.connection() as conn:
                for table in ("labapplication_events", "inbox", "outbox"):
                    assert conn.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))).fetchone()[0] == 0
                conn.execute("ALTER TABLE labapplication_events DROP CONSTRAINT force_failure")
            state, fresh = store.execute(**args)
            assert fresh and state["version"] == 1
            assert not store.execute(**args)[1]
            # Even an eventless command needs an atomic durable reply and Inbox.
            reply = message("reply.delivery.created", oid, {}, seed="retry")
            args.update(message_id=str(uuid4()), decide=lambda _: Decision(messages=[reply]))
            assert store.execute(**args)[1]
            assert not store.execute(**args)[1]
            with store.connection() as conn:
                assert conn.execute("SELECT count(*) FROM inbox").fetchone()[0] == 2
                assert conn.execute("SELECT count(*) FROM outbox").fetchone()[0] == 2
                assert conn.execute("SELECT count(*) FROM labapplication_events").fetchone()[0] == 1
                envelope = conn.execute("SELECT payload FROM outbox WHERE routing_key='reply.delivery.created'").fetchone()[0]
                integration = conn.execute("SELECT message_id::text FROM outbox WHERE routing_key='integration.delivery.created'").fetchone()[0]
                assert envelope["data"]["integration_event_ids"] == [integration]
            next_args = dict(args, message_id=None, decide=lambda _: Decision(events=[("DeliveryStarted", {"order_id": oid})]))
            assert store.execute(**next_args)[0]["version"] == 2
            with store.connection() as conn:
                assert conn.execute("SELECT count(*) FROM labapplication_snapshots").fetchone()[0] == 1
            assert store.read("delivery", oid)[0]["status"] == "STARTED"
            # The public token is the actual persisted OrderCreated Event ID,
            # not the UUID of a notification or a separately generated Saga ID.
            from app.order.application import create_order
            created = create_order(store, {"consumer_id": "c", "restaurant_id": "r",
                "items": [{"menu_item_id": "pizza", "name": "Pizza", "price": 18, "quantity": 1}]})
            token = created["event_id"]
            assert created["saga_token"] == token
            with store.connection() as conn:
                notice = conn.execute("SELECT payload FROM outbox WHERE routing_key='order.created'").fetchone()[0]
                event = conn.execute("SELECT message_id::text FROM outbox WHERE routing_key='integration.order.created'").fetchone()[0]
            assert event == token == notice["saga_id"]
            assert notice["data"]["integration_event_ids"] == [token]
        finally:
            store.close()
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
