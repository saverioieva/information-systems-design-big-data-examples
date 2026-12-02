"""Framework-backed aggregates, preserving the lecture's pure command decisions.

Domain event type and payload are explicit business fields; the framework
owns event creation, mutation/version checking, mapping, replay and snapshots.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from eventsourcing.domain import Aggregate
from eventsourcing.application import Application

from eventsourcing.utils import register_topic

from app.domain import apply
from app.shared.contracts import stable_id


def originator_id(stream: str) -> UUID:
    # Business UUIDs keep their identity. The Saga's logical key is saga:<order-id>.
    try:
        return UUID(stream)
    except ValueError:
        return UUID(stable_id("aggregate", stream))


class LabAggregate(Aggregate):
    class Created(Aggregate.Created):
        aggregate_id: str
        aggregate_type: str
        role: str
        event_type: str
        payload: dict[str, Any]
        event_id: str

    class Changed(Aggregate.Event):
        aggregate_id: str
        aggregate_type: str
        event_type: str
        payload: dict[str, Any]
        event_id: str

        def apply(self, aggregate: LabAggregate) -> None:
            aggregate.state = apply(aggregate.role, aggregate.state, {
                "type": self.event_type, "data": self.payload,
                "version": self.originator_version,
            })
            aggregate.state["event_id"] = self.event_id

    def __init__(self, aggregate_id: str, aggregate_type: str, role: str,
                 event_type: str, payload: dict[str, Any], event_id: str):
        self.aggregate_id = aggregate_id
        self.aggregate_type = aggregate_type
        self.role = role
        self.state = apply(role, {"exists": False, "version": 0}, {
            "type": event_type, "data": payload, "version": 1,
        })
        self.state["event_id"] = event_id
        if role == "order" and event_type == "OrderCreated":
            self.state["saga_token"] = event_id

    @classmethod
    def first(cls, stream, aggregate_type, role, kind, payload, event_id=None):
        return cls._create(cls.Created, id=originator_id(stream), aggregate_id=stream,
                           aggregate_type=aggregate_type, role=role, event_type=kind,
                           payload=payload, event_id=event_id or str(uuid4()))

    def append(self, kind, payload, event_id=None):
        self.trigger_event(self.Changed, aggregate_id=self.aggregate_id,
                           aggregate_type=self.aggregate_type, event_type=kind,
                           payload=payload, event_id=event_id or str(uuid4()))


class LabApplication(Application):
    # A two-event interval makes snapshots visible even in the short teaching Saga.
    snapshotting_intervals = {LabAggregate: 2}


# Stored events/snapshots from the previous package layout must still resolve.

register_topic("lab.es_model:LabAggregate", LabAggregate)
register_topic("lab.es_model:LabAggregate.Created", LabAggregate.Created)
register_topic("lab.es_model:LabAggregate.Changed", LabAggregate.Changed)
