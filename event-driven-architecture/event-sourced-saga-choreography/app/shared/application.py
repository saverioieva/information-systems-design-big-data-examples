"""Local application service: event handler -> typed command -> Aggregate -> Event Store.

PostgreSQL EventStore.execute commits domain events, outgoing integration messages
and the received message ID in one local transaction; the publisher runs later.
"""
from __future__ import annotations

from typing import TYPE_CHECKING
from app.domain import DomainCommand, process
if TYPE_CHECKING:
    from app.shared.storage import EventStore


class AggregateApplicationService:
    def __init__(self, store: EventStore, role: str, aggregate_type: str):
        self.store = store
        self.role = role
        self.aggregate_type = aggregate_type

    def execute(self, command: DomainCommand, *, message_id: str | None = None):
        return self.store.execute(
            role=self.role, aggregate_type=self.aggregate_type,
            aggregate_id=command.order_id, message_id=message_id,
            decide=lambda state: process(command, state),
        )
