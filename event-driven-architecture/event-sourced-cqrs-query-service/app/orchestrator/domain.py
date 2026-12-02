"""Orchestrator owns its commands and event application rules."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from app.shared.contracts import Decision



def apply_event(state: dict[str, Any], kind: str, data: dict[str, Any]) -> dict[str, Any]:
    if kind == "SagaOrchestratorCreated":
        state.update(order_id=data["order_id"], status="RUNNING", step="CREATED",
                     pivot_passed=False, context=data.get("context", {}),
                     required_event_ids=data.get("integration_event_ids") or None,
                     saga_token=(data.get("integration_event_ids") or [None])[0])
    elif kind == "SagaCommandRequested":
        state["step"] = data["step"]
    elif kind == "SagaReplyReceived":
        state["last_reply"] = data["reply_type"]
        previous = state.get("required_event_ids")
        received = data.get("integration_event_ids")
        # Do not issue a partial token for streams from older lab versions.
        state["required_event_ids"] = (list(dict.fromkeys(previous + received))
                                       if previous and received else None)
        if data["reply_type"] == "reply.account.authorized":
            state["pivot_passed"] = True
    elif kind == "SagaCompleted":
        state.update(status="COMPLETED", step="DONE")
    elif kind == "SagaCompensated":
        state.update(status="COMPENSATED", step="DONE")
    return state
