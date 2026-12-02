"""MongoDB Order History read model.

An order and its per-source version checkpoints live in ONE Mongo document.
One conditional document update atomically records each delivered Integration
Event ID and evolves the materialized state for new source versions.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import os
from uuid import uuid4

from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

from app.query.projection_snapshot import SourceProjection, take_snapshot, load_snapshot


from app.query.projection_rules import ProjectionNotReady, changes_for


SOURCES = ("order", "accounting", "kitchen", "delivery")


def empty_view(order_id):
    return {"_id": order_id, "consumer_id": None, "restaurant_id": None, "total": None,
            "order_status": "UNKNOWN", "payment_status": "NOT_STARTED",
            "kitchen_status": "NOT_STARTED", "delivery_status": "NOT_STARTED",
            "source_versions": {}, "processed_message_ids": [], "aggregate_snapshots": {},
            "revision": 0, "updated_at": datetime.now(timezone.utc)}


class QueryStore:
    def __init__(self, uri: str | None = None, client: Any | None = None):
        self.client = client if client is not None else MongoClient(
            uri or os.getenv("MONGODB_URI", "mongodb://history-db:27017/"),
            serverSelectionTimeoutMS=2500,
        )
        self.database = self.client[os.getenv("MONGODB_DATABASE", "order_history")]
        self.orders = self.database["order_history"]
        self.snapshots = self.database["aggregate_snapshots"]
        self.checkpoints = self.database["projection_checkpoints"]

    def ensure_schema(self) -> None:
        self.client.admin.command("ping")
        self.orders.create_index("consumer_id")

    def project(self, envelope: dict[str, Any]) -> bool:
        """Record each message once and update state only for newer source versions.

        Kafka and RabbitMQ can redeliver events. Ordering is tracked PER source
        Aggregate (order/accounting/kitchen/delivery), never across independent services.
        """
        kind = envelope["type"]
        if not kind.startswith("integration."):
            raise ValueError(f"Not an integration event: {kind}")
        source = envelope["source"]
        if source not in SOURCES or not kind.startswith(f"integration.{source}."):
            raise ValueError(f"Unknown integration event source: {source}")
        order_id = envelope["order_id"]
        version = int(envelope["version"])
        if version <= 0:
            raise ValueError("Source version must be positive")
        changes_for(kind, envelope.get("data", {}))  # validate before inserting a placeholder
        for _ in range(20):
            current = self.orders.find_one({"_id": order_id})
            if current is None:
                try:
                    self.orders.insert_one(empty_view(order_id))
                except DuplicateKeyError:
                    pass  # Another concurrent worker created this document.
                continue
            if envelope["message_id"] in current.get("processed_message_ids", []):
                return False
            # Reconstruct only the local state of this source from its latest
            # framework snapshot, then apply the new incremental observation.
            previous = current.get("aggregate_snapshots", {}).get(source)
            if previous is None and current.get("source_versions", {}).get(source, 0):
                raise RuntimeError("Legacy projection lacks aggregate snapshots; rebuild from Kafka")
            aggregate = load_snapshot(previous) if previous else SourceProjection(source, order_id)
            if aggregate.source != source or aggregate.order_id != order_id:
                raise RuntimeError("Query-side snapshot identity mismatch")
            aggregate.observe(version, kind, envelope.get("data", {}))
            set_fields = {"updated_at": datetime.now(timezone.utc), **aggregate.fields,
                          f"source_versions.{source}": aggregate.source_version,
                          f"aggregate_snapshots.{source}": take_snapshot(aggregate)}
            update = {
                "$set": set_fields,
                "$addToSet": {"processed_message_ids": envelope["message_id"]},
                "$inc": {"revision": 1},
            }
            result = self.orders.update_one(
                {"_id": order_id, "revision": current["revision"]}, update
            )
            if result.modified_count:
                return True
        raise RuntimeError("Concurrent MongoDB projection updates did not converge")

    def find_order(self, order_id: str, event_id: str | None = None) -> dict[str, Any] | None:
        # Read the projection and the exact-event marker from ONE Mongo document.
        document = self.orders.find_one({"_id": order_id})
        if event_id is not None and (document is None or event_id not in document.get("processed_message_ids", [])):
            raise ProjectionNotReady(event_id)
        if document is None:
            return None
        return {
            "order_id": document["_id"],
            "consumer_id": document.get("consumer_id"),
            "restaurant_id": document.get("restaurant_id"),
            "total": document.get("total"),
            "order_status": document.get("order_status"),
            "payment_status": document.get("payment_status"),
            "kitchen_status": document.get("kitchen_status"),
            "delivery_status": document.get("delivery_status", "NOT_STARTED"),
            "updated_at": document["updated_at"].isoformat(),
            "source_versions": document.get("source_versions", {}),
        }

    def save_checkpoint(self, topic: str, offsets: dict[str, int]) -> dict[str, Any]:
        """Offline only: consumer must be stopped before reading offsets/docs.

        The manifest is switched only after every snapshot has been copied.
        A crash during creation leaves the previous complete generation usable.
        """
        generation = str(uuid4())
        count = 0
        for doc in self.orders.find({}):
            sources = doc.get("aggregate_snapshots", {})
            if set(sources) != set(doc["source_versions"]):
                raise RuntimeError("Cannot checkpoint a legacy or incomplete source snapshot")
            # Validate snapshot identity and versions before making it reusable.
            for name, encoded in sources.items():
                aggregate = load_snapshot(encoded)
                if (aggregate.order_id != doc["_id"] or aggregate.source != name
                        or aggregate.source_version != doc["source_versions"][name]):
                    raise RuntimeError("Invalid source snapshot")
            self.snapshots.insert_one({"generation": generation, "order_id": doc["_id"],
                "sources": sources, "processed_message_ids": doc["processed_message_ids"],
                "revision": doc["revision"], "updated_at": doc["updated_at"]})
            count += 1
        manifest = {"_id": "active", "generation": generation, "topic": topic,
                    "offsets": offsets, "orders": count, "created_at": datetime.now(timezone.utc)}
        self.checkpoints.replace_one({"_id": "active"}, manifest, upsert=True)
        self.snapshots.delete_many({"generation": {"$ne": generation}})
        return manifest

    def active_checkpoint(self):
        result = self.checkpoints.find_one({"_id": "active"})
        if result is None:
            raise RuntimeError("No snapshot checkpoint. Run make snapshot-projection first.")
        return result

    def restore_checkpoint(self, manifest) -> int:
        """Offline only: reconstruct view columns from local source snapshots.

        Do not restart the consumer until its offsets have also been reset.
        """
        docs = list(self.snapshots.find({"generation": manifest["generation"]}))
        if len(docs) != manifest["orders"]:
            raise RuntimeError("Incomplete snapshot generation")
        restored = []
        for doc in docs:
            view = empty_view(doc["order_id"])
            for name, encoded in doc["sources"].items():
                aggregate = load_snapshot(encoded)
                if aggregate.source != name or aggregate.order_id != doc["order_id"]:
                    raise RuntimeError("Snapshot identity mismatch")
                view.update(aggregate.fields)
                view["source_versions"][name] = aggregate.source_version
            view.update(aggregate_snapshots=doc["sources"],
                        processed_message_ids=doc["processed_message_ids"],
                        revision=doc["revision"], updated_at=doc["updated_at"])
            restored.append(view)
        # All snapshots validated before clearing the live derived collection.
        self.orders.delete_many({})
        if restored:
            self.orders.insert_many(restored)
        return len(restored)

    def reset(self) -> None:
        """Lab-only: delete derived MongoDB documents, never source events."""
        self.orders.delete_many({})

    def stats(self) -> dict[str, int]:
        # Each distinct handled message increments revision in the same atomic update.
        return {"orders": self.orders.count_documents({}),
                "processed_messages": sum(doc.get("revision", 0)
                                          for doc in self.orders.find({}, {"revision": 1}))}
