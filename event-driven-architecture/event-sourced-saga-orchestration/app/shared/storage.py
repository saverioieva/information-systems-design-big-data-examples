"""Framework PostgreSQL recorder + atomic Inbox/Outbox extension.

The Python eventsourcing library owns aggregate persistence and snapshots.
The recorder hook adds messaging records within the SAME local transaction.
RabbitMQ publication is deliberately outside that transaction.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from typing import Any, Callable
from uuid import uuid4
import logging
import os

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.types.json import Jsonb
from eventsourcing.application import AggregateNotFoundError
from eventsourcing.postgres import PostgresApplicationRecorder
from eventsourcing.persistence import IntegrityError

from app.shared.contracts import Decision, integration_message
from app.shared.es_model import LabAggregate, LabApplication, originator_id

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS inbox (
    message_id UUID PRIMARY KEY,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS outbox (
    outbox_id BIGSERIAL PRIMARY KEY,
    message_id UUID UNIQUE NOT NULL,
    routing_key TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    published_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_outbox_pending ON outbox(outbox_id) WHERE published_at IS NULL;
CREATE TABLE IF NOT EXISTS saga_reply_publications (
    event_id UUID PRIMARY KEY,
    published_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

# Read-only teaching views over the framework's actual serialized event table.
# No second event store or mutable stream head is maintained.
VIEWS = """
CREATE OR REPLACE VIEW events AS
SELECT (decoded->>'event_id')::uuid AS event_id,
       decoded->>'aggregate_id' AS aggregate_id,
       decoded->>'aggregate_type' AS aggregate_type,
       originator_version AS version,
       decoded->>'event_type' AS event_type,
       decoded->'payload' AS payload,
       (decoded->'timestamp'->>'_data_')::timestamptz AS occurred_at,
       originator_id, topic, notification_id
FROM (SELECT *, convert_from(state, 'UTF8')::jsonb AS decoded
      FROM labapplication_events) AS native;
CREATE OR REPLACE VIEW aggregate_heads AS
SELECT aggregate_id, aggregate_type, max(version) AS version
FROM events GROUP BY aggregate_id, aggregate_type;
"""


class DuplicateDelivery(Exception):
    pass


class ConcurrentDecision(Exception):
    pass


class MessagingRecorder(PostgresApplicationRecorder):
    """The 9.4.4 recorder invokes this hook inside its insert transaction."""
    def _insert_events(self, curs, stored_events, **kwargs):
        stream = kwargs.get("stream_id")
        if stream is None:
            raise ValueError("Every lab write requires its expected stream version")
        # Claim Inbox and validate expected version even for a reply-only write.
        # An advisory xact lock serializes decisions on this stream, including
        # commands producing zero events. The library's PK is a second safeguard.
        curs.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (str(stream),))
        message_id = kwargs.get("inbound_id")
        if message_id is not None:
            curs.execute("INSERT INTO inbox(message_id) VALUES (%s) ON CONFLICT DO NOTHING RETURNING message_id",
                         (message_id,))
            if curs.fetchone() is None:
                raise DuplicateDelivery(message_id)
        curs.execute("SELECT coalesce(max(originator_version), 0) AS version "
                     "FROM labapplication_events WHERE originator_id=%s", (stream,))
        if curs.fetchone()["version"] != kwargs["expected_version"]:
            raise ConcurrentDecision(str(stream))
        for msg in kwargs.get("outgoing", []):
            curs.execute("INSERT INTO outbox(message_id,routing_key,payload) VALUES (%s,%s,%s) "
                         "ON CONFLICT(message_id) DO NOTHING",
                         (msg["message_id"], msg["type"], Jsonb(msg)))
        super()._insert_events(curs, stored_events, **kwargs)


class EventStore:
    def __init__(self, url: str | None = None):
        self.url = url or os.environ["DATABASE_URL"]
        self._app = None

    @contextmanager
    def connection(self):
        with psycopg.connect(self.url, autocommit=True) as connection:
            yield connection

    @property
    def app(self):
        if self._app is None:
            config = conninfo_to_dict(self.url)
            self._app = LabApplication(env={
                "PERSISTENCE_MODULE": "eventsourcing.postgres",
                "APPLICATION_RECORDER_TOPIC": "app.shared.storage:MessagingRecorder",
                "POSTGRES_DBNAME": config["dbname"], "POSTGRES_HOST": config["host"],
                "POSTGRES_PORT": config.get("port", "5432"), "POSTGRES_USER": config["user"],
                "POSTGRES_PASSWORD": config.get("password", ""),
                "POSTGRES_POOL_SIZE": "2", "POSTGRES_MAX_OVERFLOW": "2",
                "POSTGRES_CONNECT_TIMEOUT": "5", "IS_SNAPSHOTTING_ENABLED": "y",
            })
        return self._app

    def close(self):
        if self._app is not None:
            self._app.close()
            self._app = None

    def ensure_schema(self) -> None:
        with self.connection() as connection:
            # Refuse to silently start with an incompatible, previous custom store.
            legacy = connection.execute("SELECT relkind FROM pg_class WHERE oid=to_regclass('public.events')").fetchone()
            if legacy and legacy[0] != "v":
                raise RuntimeError("Legacy custom Event Store detected. Use a fresh project or back up and reset the lab.")
            connection.execute(SCHEMA)
        _ = self.app  # framework creates native event and snapshot tables
        with self.connection() as connection:
            connection.execute(VIEWS)

    def _load(self, aggregate_id):
        try:
            return self.app.repository.get(originator_id(aggregate_id))
        except AggregateNotFoundError:
            return None

    @staticmethod
    def _state(aggregate):
        return deepcopy(aggregate.state) if aggregate is not None else {"exists": False, "version": 0}

    def read(self, role: str, aggregate_id: str, *, include_history: bool = True):
        aggregate = self._load(aggregate_id)
        if aggregate is not None and aggregate.role != role:
            raise RuntimeError("Aggregate role mismatch")
        history = []
        if aggregate is not None and include_history:
            # Only the explicit /events endpoint needs the full event stream.
            history = [{"event_id": ev.event_id, "version": ev.originator_version,
                        "type": ev.event_type, "data": ev.payload}
                       for ev in self.app.events.get(aggregate.id, lte=aggregate.version)]
        return self._state(aggregate), history

    def _seen(self, message_id):
        if message_id is None:
            return False
        with self.connection() as connection:
            return connection.execute("SELECT 1 FROM inbox WHERE message_id=%s", (message_id,)).fetchone() is not None

    def execute(self, *, role: str, aggregate_type: str, aggregate_id: str,
                message_id: str | None, decide: Callable[[dict[str, Any]], Decision]):
        """Retry a conflicting decision against a fresh framework repository read."""
        for _ in range(10):
            if self._seen(message_id):
                return self._state(self._load(aggregate_id)), False
            aggregate = self._load(aggregate_id)
            if aggregate is not None and aggregate.role != role:
                raise RuntimeError("Aggregate role mismatch")
            state = self._state(aggregate)
            expected = state["version"]
            decision = decide(state)
            outgoing = []
            for i, (kind, payload) in enumerate(decision.events, start=1):
                eid = str(uuid4())
                if aggregate is None:
                    aggregate = LabAggregate.first(aggregate_id, aggregate_type, role, kind, payload, eid)
                else:
                    aggregate.append(kind, payload, eid)
                integration = integration_message(role, kind, aggregate_id, expected + i, eid, payload)
                if integration is not None:
                    outgoing.append(integration)
            outgoing.extend(decision.messages)
            # EventStore.put() invokes our recorder even with an empty event list.
            # Keep snapshotting outside the write transaction: snapshots are derived,
            # never part of correctness. A snapshot failure must not undo the command.
            pending = aggregate.collect_events() if aggregate is not None else []
            try:
                self.app.events.put(pending, stream_id=originator_id(aggregate_id),
                                    expected_version=expected, inbound_id=message_id, outgoing=outgoing)
            except DuplicateDelivery:
                return self._state(self._load(aggregate_id)), False
            except ConcurrentDecision:
                continue
            except IntegrityError:
                # Only retry a conflict if another write actually advanced this stream.
                if self._seen(message_id):
                    return self._state(self._load(aggregate_id)), False
                if self._state(self._load(aggregate_id))["version"] != expected:
                    continue
                raise
            for ev in pending:
                if ev.originator_version % self.app.snapshotting_intervals[LabAggregate] == 0:
                    try:
                        self.app.take_snapshot(ev.originator_id, version=ev.originator_version)
                    except Exception:
                        log.exception("Optional snapshot failed; committed events remain authoritative")
            return self._state(aggregate), True
        raise RuntimeError("Concurrent decisions did not converge")

    def send_pending(self, publish: Callable[[str, dict[str, Any]], None], batch: int = 50) -> int:
        """Broker confirmation happens before marking sent; crash => safe redelivery."""
        count = 0
        with self.connection() as connection:
            for _ in range(batch):
                with connection.transaction():
                    row = connection.execute(
                        "SELECT outbox_id,routing_key,payload FROM outbox "
                        "WHERE published_at IS NULL ORDER BY outbox_id "
                        "LIMIT 1 FOR UPDATE SKIP LOCKED",
                    ).fetchone()
                    if row is None:
                        return count
                    outbox_id, routing_key, payload = row
                    publish(routing_key, payload)
                    connection.execute("UPDATE outbox SET published_at=now() WHERE outbox_id=%s", (outbox_id,))
                    count += 1
        return count

    def send_pending_reply_events(self, publish: Callable[[str, dict[str, Any]], None],
                                  batch: int = 50) -> int:
        """SagaReplyRequestedEvent handler: publish from durable event history.

        Scan the Event Store after commit, publish with a RabbitMQ confirmation,
        then advance the independent delivery checkpoint. A crash between
        broker publish and checkpoint may resend: recipient Inbox deduplicates.
        The Event Store event (not a reply Outbox row) is the persisted intent.
        """
        count = 0
        with self.connection() as connection:
            for _ in range(batch):
                with connection.transaction():
                    row = connection.execute(
                        "SELECT (convert_from(e.state, 'UTF8')::jsonb->>'event_id')::uuid, convert_from(e.state, 'UTF8')::jsonb->'payload' FROM labapplication_events e "
                        "WHERE convert_from(e.state, 'UTF8')::jsonb->>'event_type'='SagaReplyRequestedEvent' "
                        "AND NOT EXISTS (SELECT 1 FROM saga_reply_publications p "
                        "WHERE p.event_id=(convert_from(e.state, 'UTF8')::jsonb->>'event_id')::uuid) "
                        "ORDER BY e.notification_id "
                        "LIMIT 1 FOR UPDATE OF e SKIP LOCKED"
                    ).fetchone()
                    if row is None:
                        return count
                    event_id, payload = row
                    reply = payload["reply"]
                    publish(reply["type"], reply)
                    connection.execute(
                        "INSERT INTO saga_reply_publications(event_id) VALUES (%s)",
                        (event_id,),
                    )
                    count += 1
        return count

    def requeue_integration(self) -> int:
        with self.connection() as connection:
            with connection.transaction():
                cursor = connection.execute(
                    "UPDATE outbox SET published_at=NULL WHERE routing_key LIKE 'integration.%'"
                )
                return cursor.rowcount

    def stats(self) -> dict[str, Any]:
        with self.connection() as connection:
            return {
                "events": connection.execute("SELECT count(*) FROM events").fetchone()[0],
                "inbox": connection.execute("SELECT count(*) FROM inbox").fetchone()[0],
                "outbox_pending": connection.execute(
                    "SELECT count(*) FROM outbox WHERE published_at IS NULL"
                ).fetchone()[0],
                "pseudo_reply_pending": connection.execute(
                    "SELECT count(*) FROM labapplication_events e "
                    "WHERE convert_from(e.state, 'UTF8')::jsonb->>'event_type'='SagaReplyRequestedEvent' "
                    "AND NOT EXISTS (SELECT 1 FROM saga_reply_publications p "
                    "WHERE p.event_id=(convert_from(e.state, 'UTF8')::jsonb->>'event_id')::uuid)"
                ).fetchone()[0],
                "pseudo_reply_published": connection.execute(
                    "SELECT count(*) FROM saga_reply_publications"
                ).fetchone()[0],
            }
