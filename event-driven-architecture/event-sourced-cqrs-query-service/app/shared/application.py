"""Application layer: transactional Event Store + Aggregate decisions + Saga reply Outbox.

This coordinates the domain's process(command) with reliable Inbox/Outbox storage.
Neither the domain nor the Aggregate knows RabbitMQ routing keys or reply messages.
"""
from __future__ import annotations

from typing import Any, Callable

from app.domain import Decision, DomainCommand, apply, process
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.shared.storage import EventStore


class AggregateApplicationService:
    def __init__(self, store: EventStore, role: str, aggregate_type: str):
        self.store = store
        self.role = role
        self.aggregate_type = aggregate_type

    def execute(self, command: DomainCommand, *, message_id: str | None,
                reply_for: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
                messages_for: Callable[[Decision], list[dict[str, Any]]] | None = None):
        def decide(state: dict[str, Any]) -> Decision:
            decision = process(command, state)
            if reply_for is not None:
                # Reuse the same apply() as replay to derive the actual outcome.
                next_state = state
                for event_type, payload in decision.events:
                    next_state = apply(self.role, next_state, {"type": event_type, "data": payload,
                                                              "version": next_state["version"] + 1})
                reply = reply_for(next_state)
                # Outbox-only strategy: the participant records a reply intent
                # atomically, without introducing a technical pseudo-event into
                # the authoritative domain Aggregate stream. This also works
                # when the command produces no new business event.
                decision.messages.append(reply)
            if messages_for is not None:
                decision.messages.extend(messages_for(decision))
            return decision

        return self.store.execute(
            role=self.role, aggregate_type=self.aggregate_type,
            aggregate_id=command.order_id, message_id=message_id, decide=decide,
        )
