"""Clean MongoDB view, local framework snapshots and projection metadata.

The three live collections are updated in one replica-set transaction. Kafka
commits its offset only after the transaction succeeds. Snapshots are taken
on the first and each even-numbered observation of each source;
metadata keeps only the short incremental tail since the latest snapshot.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import os
from uuid import uuid4

from pymongo import MongoClient
from pymongo.errors import CollectionInvalid
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern
from pymongo.read_preferences import ReadPreference

from app.query.projection_snapshot import SourceProjection, take_snapshot, load_snapshot
from app.query.projection_rules import require_events, changes_for

SOURCES = ("order", "accounting", "kitchen", "delivery")
SNAPSHOT_INTERVAL = 2
DEFAULT_URI = "mongodb://history-db:27017/?replicaSet=rs0&directConnection=true"


def empty_view(order_id):
    return {"_id": order_id, "consumer_id": None, "restaurant_id": None, "total": None,
            "order_status": "UNKNOWN", "payment_status": "NOT_STARTED",
            "kitchen_status": "NOT_STARTED", "delivery_status": "NOT_STARTED"}


def empty_metadata(order_id):
    return {"_id": order_id, "source_versions": {}, "processed_message_ids": [],
            "pending_observations": {}, "saga_outcome": None, "revision": 0, "updated_at": datetime.now(timezone.utc)}


def restore_source(order_id, source, encoded, tail):
    aggregate = load_snapshot(encoded) if encoded else SourceProjection(source, order_id)
    if aggregate.source != source or aggregate.order_id != order_id:
        raise RuntimeError("Query-side snapshot identity mismatch")
    for observation in tail:
        aggregate.observe(observation["version"], observation["kind"], observation["data"])
    return aggregate


class QueryStore:
    def __init__(self, uri: str | None = None, client: Any | None = None,
                 database: str | None = None):
        self.client = client if client is not None else MongoClient(
            uri or os.getenv("MONGODB_URI", DEFAULT_URI), serverSelectionTimeoutMS=2500,
            tz_aware=True,
        )
        self.database = self.client[database or os.getenv("MONGODB_DATABASE", "order_history")]
        self.orders = self.database["order_history"]
        self.metadata = self.database["projection_metadata"]
        self.snapshots = self.database["aggregate_snapshots"]
        self.checkpoints = self.database["projection_checkpoints"]

    def transaction(self, action):
        with self.client.start_session() as session:
            return session.with_transaction(action, read_concern=ReadConcern("snapshot"),
                                            write_concern=WriteConcern("majority"),
                                            read_preference=ReadPreference.PRIMARY)

    def ensure_schema(self) -> None:
        hello = self.client.admin.command("hello")
        if not hello.get("setName") or not hello.get("isWritablePrimary"):
            raise RuntimeError("History requires a writable MongoDB replica set")
        # Explicit creation outside transactions, including on an empty database.
        for collection in (self.orders, self.metadata, self.snapshots,
                           self.checkpoints):
            if collection.name not in self.database.list_collection_names():
                try:
                    self.database.create_collection(collection.name)
                except CollectionInvalid:
                    pass
        if self.orders.find_one({"source_versions": {"$exists": True}}, {"_id": 1}):
            raise RuntimeError("Old MongoDB layout: run make reset before make up")
        self.orders.create_index("consumer_id")
        self.checkpoints.create_index([("generation", 1), ("order_id", 1)])

    def _write_order(self, view, meta, sources, session):
        order_id = view["_id"]
        self.orders.replace_one({"_id": order_id}, view, upsert=True, session=session)
        self.metadata.replace_one({"_id": order_id}, meta, upsert=True, session=session)
        self.snapshots.replace_one({"_id": order_id}, {"_id": order_id, "sources": sources},
                                   upsert=True, session=session)

    def project(self, envelope: dict[str, Any]) -> bool:
        kind, source = envelope["type"], envelope["source"]
        if source == "saga" and kind in ("integration.saga.completed", "integration.saga.compensated"):
            return self.project_saga_outcome(envelope)
        if source not in SOURCES or not kind.startswith(f"integration.{source}."):
            raise ValueError(f"Unknown integration event: {kind}, source: {source}")
        order_id, version = envelope["order_id"], int(envelope["version"])
        if version <= 0:
            raise ValueError("Source version must be positive")
        data = envelope.get("data", {})
        changes_for(kind, data)  # validate before opening transaction

        def apply(session):
            view = self.orders.find_one({"_id": order_id}, session=session)
            meta = self.metadata.find_one({"_id": order_id}, session=session)
            snapshots = self.snapshots.find_one({"_id": order_id}, session=session)
            if not (view is None and meta is None and snapshots is None):
                if view is None or meta is None or snapshots is None:
                    raise RuntimeError("Incomplete projection; restore checkpoint or rebuild")
            view = view if view is not None else empty_view(order_id)
            meta = meta if meta is not None else empty_metadata(order_id)
            sources = snapshots["sources"] if snapshots is not None else {}
            if envelope["message_id"] in meta["processed_message_ids"]:
                return False
            tail = meta["pending_observations"].get(source, [])
            aggregate = restore_source(order_id, source, sources.get(source), tail)
            if aggregate.source_version != meta["source_versions"].get(source, 0):
                raise RuntimeError("Snapshot/tail version mismatch")
            aggregate.observe(version, kind, data)
            tail.append({"version": version, "kind": kind, "data": data})
            observations = aggregate.version - 1  # version 1 is local Created
            # Bound the tail between periodic snapshots.
            snapshot_due = (source not in sources or observations % SNAPSHOT_INTERVAL == 0
                            or len(tail) >= SNAPSHOT_INTERVAL)
            if snapshot_due:
                sources[source] = take_snapshot(aggregate)
                meta["pending_observations"].pop(source, None)
            else:
                meta["pending_observations"][source] = tail
            view.update(aggregate.fields)
            meta["source_versions"][source] = aggregate.source_version
            meta["processed_message_ids"].append(envelope["message_id"])
            meta["revision"] += 1
            meta["updated_at"] = datetime.now(timezone.utc)
            # MongoDB retries transient write conflicts via with_transaction.
            self.orders.replace_one({"_id": order_id}, view, upsert=True, session=session)
            self.metadata.replace_one({"_id": order_id}, meta, upsert=True, session=session)
            if snapshot_due:
                self.snapshots.replace_one({"_id": order_id}, {"_id": order_id, "sources": sources},
                                           upsert=True, session=session)
            return True

        return self.transaction(apply)

    def project_saga_outcome(self, envelope):
        """Store the terminal barrier; it may arrive before some participant events."""
        oid, data = envelope["order_id"], envelope["data"]
        token, required = data["saga_token"], data["required_event_ids"]
        if (not isinstance(token, str) or not token or not isinstance(required, list)
                or token not in required or any(not isinstance(eid, str) or not eid for eid in required)
                or envelope["type"] != "integration.saga." + data["status"].lower()):
            raise ValueError("Invalid Saga outcome")
        outcome = {"saga_token": token, "status": data["status"],
                   "required_event_ids": list(dict.fromkeys(required))}
        def apply(session):
            view = self.orders.find_one({"_id": oid}, session=session)
            meta = self.metadata.find_one({"_id": oid}, session=session)
            snaps = self.snapshots.find_one({"_id": oid}, session=session)
            if not (view is None and meta is None and snaps is None) and any(x is None for x in (view, meta, snaps)):
                raise RuntimeError("Incomplete projection; restore checkpoint or rebuild")
            meta = meta if meta is not None else empty_metadata(oid)
            if envelope["message_id"] in meta["processed_message_ids"]:
                return False
            if meta.get("saga_outcome") is not None and meta["saga_outcome"] != outcome:
                raise ValueError("Conflicting Saga outcomes")
            meta["saga_outcome"] = outcome
            meta["processed_message_ids"].append(envelope["message_id"])
            meta["revision"] += 1
            meta["updated_at"] = datetime.now(timezone.utc)
            self._write_order(view if view is not None else empty_view(oid), meta,
                              snaps["sources"] if snaps is not None else {}, session)
            return True
        return self.transaction(apply)

    def find_order(self, order_id: str, event_id: str | None = None,
                   saga_token: str | None = None) -> dict[str, Any] | None:
        # Preserve the REST/GraphQL response shape. A snapshot transaction reads
        # both collections at the same instant, including the exact-event marker.
        def read(session):
            view = self.orders.find_one({"_id": order_id}, session=session)
            meta = self.metadata.find_one({"_id": order_id}, session=session)
            require_events(meta["processed_message_ids"] if meta else [], event_id, saga_token,
                           meta.get("saga_outcome") if meta else None)
            if view is None and meta is None:
                return None
            if view is None or meta is None:
                raise RuntimeError("Incomplete projection; restore checkpoint or rebuild")
            if not meta["source_versions"]:
                return None  # a terminal marker alone must not expose an empty business view
            return {"order_id": order_id, **{key: value for key, value in view.items() if key != "_id"},
                    "updated_at": meta["updated_at"].isoformat(),
                    "source_versions": meta["source_versions"]}
        return self.transaction(read)

    def save_checkpoint(self, topic: str, offsets: dict[str, int]) -> dict[str, Any]:
        """Offline: force fresh snapshots of all sources, including pending tails."""
        generation, count = str(uuid4()), 0
        for meta in self.metadata.find({}):
            order_id = meta["_id"]
            live = self.snapshots.find_one({"_id": order_id})
            if live is None or set(live["sources"]) != set(meta["source_versions"]):
                raise RuntimeError("Cannot checkpoint incomplete projection")
            sources = {}
            for name, encoded in live["sources"].items():
                aggregate = restore_source(order_id, name, encoded, meta["pending_observations"].get(name, []))
                if aggregate.source_version != meta["source_versions"][name]:
                    raise RuntimeError("Invalid source snapshot")
                sources[name] = take_snapshot(aggregate)
            self.checkpoints.insert_one({"_id": f"{generation}:{order_id}",
                "generation": generation, "order_id": order_id,
                "sources": sources, "processed_message_ids": meta["processed_message_ids"],
                "saga_outcome": meta.get("saga_outcome"),
                "revision": meta["revision"], "updated_at": meta["updated_at"]})
            count += 1
        if count != self.orders.count_documents({}):
            raise RuntimeError("Cannot checkpoint incomplete projection")
        manifest = {"_id": "active", "generation": generation, "topic": topic,
                    "offsets": offsets, "orders": count, "created_at": datetime.now(timezone.utc)}
        self.checkpoints.replace_one({"_id": "active"}, manifest, upsert=True)
        self.checkpoints.delete_many({"generation": {"$ne": generation}, "order_id": {"$exists": True}})
        return manifest

    def active_checkpoint(self):
        result = self.checkpoints.find_one({"_id": "active"})
        if result is None:
            raise RuntimeError("No snapshot checkpoint. Run make snapshot-projection first.")
        return result

    def restore_checkpoint(self, manifest) -> int:
        """Offline: validate all checkpoint snapshots before replacing live state."""
        docs = list(self.checkpoints.find({"generation": manifest["generation"], "order_id": {"$exists": True}}))
        if len(docs) != manifest["orders"]:
            raise RuntimeError("Incomplete snapshot generation")
        restored = []
        for doc in docs:
            order_id = doc["order_id"]
            view, meta = empty_view(order_id), empty_metadata(order_id)
            for name, encoded in doc["sources"].items():
                aggregate = restore_source(order_id, name, encoded, [])
                view.update(aggregate.fields)
                meta["source_versions"][name] = aggregate.source_version
            meta.update(processed_message_ids=doc["processed_message_ids"],
                        saga_outcome=doc.get("saga_outcome"),
                        revision=doc["revision"], updated_at=doc["updated_at"])
            restored.append((view, meta, doc["sources"]))
        self.reset()
        for view, meta, sources in restored:
            self.transaction(lambda session: self._write_order(view, meta, sources, session))
        return len(restored)

    def reset(self) -> None:
        """Offline only: clear live derived state, retain the saved checkpoint."""
        def clear(session):
            for collection in (self.orders, self.metadata, self.snapshots):
                collection.delete_many({}, session=session)
        self.transaction(clear)

    def stats(self) -> dict[str, int]:
        def read(session):
            return {"orders": self.orders.count_documents({}, session=session),
                    "processed_messages": sum(doc.get("revision", 0) for doc in
                                              self.metadata.find({}, {"revision": 1}, session=session))}
        return self.transaction(read)
