"""Application layer: Event Store Aggregate commands and reliable Saga replies.

Default: reply in Transactional Outbox. Optional lecture demo: persist a
SagaReplyRequestedEvent in the same participant stream. Both keep Inbox atomic.
Neither the domain nor the Aggregate interprets broker transport envelopes.
"""
from __future__ import annotations

import os
from typing import Any, Callable

from app.domain import Decision, DomainCommand, apply, process
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.shared.storage import EventStore


class AggregateApplicationService:
    def __init__(self, store: EventStore, role: str, aggregate_type: str,
                 reply_mode: str | None = None):
        self.store = store
        self.role = role
        self.aggregate_type = aggregate_type
        # Outbox is the default in all laboratories, including CQRS. The
        # alternative is opt-in for this lecture's pseudo-event demonstration.
        self.reply_mode = reply_mode or os.getenv("SAGA_REPLY_MODE", "outbox")
        if self.reply_mode not in ("outbox", "pseudo-event"):
            raise ValueError(f"Unknown SAGA_REPLY_MODE: {self.reply_mode}")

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
                if self.reply_mode == "outbox":
                    # Default: reply intent is atomically saved in Outbox.
                    decision.messages.append(reply)
                else:
                    # Richardson's alternate technique: persist a technical
                    # reply intent in the participant's own event stream.
                    # An independent Event Store subscriber publishes it later.
                    # This remains durable even for no-op domain commands.
                    decision.events.append(("SagaReplyRequestedEvent", {
                        "causation_message_id": message_id,
                        "reply": reply,
                    }))
            if messages_for is not None:
                decision.messages.extend(messages_for(decision))
            return decision

        return self.store.execute(
            role=self.role, aggregate_type=self.aggregate_type,
            aggregate_id=command.order_id, message_id=message_id, decide=decide,
        )
