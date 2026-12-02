"""Unit contract for the optional Event Store pseudo-event publisher.

No live PostgreSQL/RabbitMQ needed: fake transactions model the ordering of
broker confirmation and publication-checkpoint insertion. The SQL is still
verified end-to-end only when a real Docker stack is available.
"""
from contextlib import contextmanager
from uuid import uuid4

import pytest


class _Cursor:
    def __init__(self, row=None):
        self.row = row

    def fetchone(self):
        return self.row


class _FakeConnection:
    def __init__(self, events):
        self.events = events
        self.published = set()

    @contextmanager
    def transaction(self):
        yield

    def execute(self, sql, params=()):
        if "FROM labapplication_events e" in sql and "SELECT (convert_from" in sql:
            for event_id, payload in self.events:
                if event_id not in self.published:
                    return _Cursor((event_id, payload))
            return _Cursor(None)
        if "INSERT INTO saga_reply_publications(event_id)" in sql:
            self.published.add(params[0])
            return _Cursor(None)
        raise AssertionError(f"Unexpected SQL from publisher: {sql}")


def test_reply_event_publisher_retries_if_broker_confirmation_fails():
    pytest.importorskip("psycopg")  # Installed in the container image.
    from app.shared.storage import EventStore

    ids = [uuid4(), uuid4()]
    replies = [
        {"type": "reply.account.authorized", "message_id": str(uuid4()), "order_id": "o1"},
        {"type": "reply.account.authorized", "message_id": str(uuid4()), "order_id": "o1"},
    ]
    db = _FakeConnection(list(zip(ids, [{"reply": r} for r in replies])))
    store = EventStore(url="unused")

    @contextmanager
    def use_fake():
        yield db

    store.connection = use_fake

    def failed_confirm(_route, _reply):
        raise RuntimeError("Broker confirmation unavailable")

    with pytest.raises(RuntimeError, match="Broker confirmation"):
        store.send_pending_reply_events(failed_confirm)
    assert db.published == set(), "Never checkpoint an unconfirmed message"

    delivered = []

    def confirmed(route, reply):
        delivered.append((route, reply["message_id"]))

    assert store.send_pending_reply_events(confirmed) == 2
    assert delivered == [(r["type"], r["message_id"]) for r in replies]
    assert db.published == set(ids)
    assert store.send_pending_reply_events(confirmed) == 0
    assert len(delivered) == 2, "Already-checkpointed events must not be sent again"
