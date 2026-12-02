"""Query-side aggregate snapshots, built locally from incremental integration events.

The local aggregate contains only query-relevant source state, not the source
service's private domain object. Its framework version counts local observations;
source_version separately tracks the originating aggregate's version.
"""
from __future__ import annotations

import json
from uuid import UUID
from typing import Any

from eventsourcing.domain import Aggregate, Snapshot, event
from eventsourcing.persistence import Mapper, JSONTranscoder, UUIDAsHex, DatetimeAsISO, DecimalAsStr, StoredEvent

from eventsourcing.utils import register_topic

from app.query.projection_rules import changes_for


class SourceProjection(Aggregate):
    @event("Created")
    def __init__(self, source: str, order_id: str):
        self.source = source
        self.order_id = order_id
        self.source_version = 0
        self.fields: dict[str, Any] = {}

    @event("Observed")
    def observe(self, version: int, kind: str, data: dict[str, Any]):
        changes = changes_for(kind, data)
        if version > self.source_version:
            self.fields.update(changes)
            self.source_version = version
        elif kind == "integration.order.created":
            # In this specific lab, each status event assigns a complete status;
            # the only other projected facts are immutable creation metadata.
            # Do NOT generalize this rule to arbitrary incremental deltas.
            for field in ("consumer_id", "restaurant_id", "total"):
                self.fields.setdefault(field, changes[field])


def mapper():
    transcoder = JSONTranscoder()
    for encoding in (UUIDAsHex(), DatetimeAsISO(), DecimalAsStr()):
        transcoder.register(encoding)
    return Mapper(transcoder=transcoder)


def take_snapshot(aggregate: SourceProjection) -> dict[str, Any]:
    # The framework constructs and serializes the Snapshot. Keep JSON readable
    # in Mongo Express instead of storing an opaque byte array.
    aggregate.collect_events()
    stored = mapper().to_stored_event(Snapshot.take(aggregate))
    return {"originator_id": str(stored.originator_id),
            "originator_version": stored.originator_version,
            "topic": stored.topic, "state": json.loads(stored.state)}


def load_snapshot(document: dict[str, Any]) -> SourceProjection:
    stored = StoredEvent(originator_id=UUID(document["originator_id"]),
                         originator_version=int(document["originator_version"]),
                         topic=document["topic"],
                         state=json.dumps(document["state"]).encode("utf-8"))
    return mapper().to_domain_event(stored).mutate(None)


# Existing MongoDB snapshots retain the old aggregate topic.

register_topic("lab.projection_snapshot:SourceProjection", SourceProjection)
register_topic("lab.projection_snapshot:SourceProjection.Created", SourceProjection.Created)
register_topic("lab.projection_snapshot:SourceProjection.Observed", SourceProjection.Observed)
