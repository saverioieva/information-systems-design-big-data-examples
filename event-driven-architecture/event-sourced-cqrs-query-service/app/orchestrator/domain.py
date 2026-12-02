"""Orchestrator owns its commands and event application rules."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from app.shared.contracts import Decision



def apply_event(state: dict[str, Any], kind: str, data: dict[str, Any]) -> dict[str, Any]:
    if kind == "SagaOrchestratorCreated":
        state.update(order_id=data["order_id"], status="RUNNING", step="CREATED",
                     pivot_passed=False, context=data.get("context", {}))
    elif kind == "SagaCommandRequested":
        state["step"] = data["step"]
    elif kind == "SagaReplyReceived":
        state["last_reply"] = data["reply_type"]
        if data["reply_type"] == "reply.account.authorized":
            state["pivot_passed"] = True
    elif kind == "SagaCompleted":
        state.update(status="COMPLETED", step="DONE")
    elif kind == "SagaCompensated":
        state.update(status="COMPENSATED", step="DONE")
    return state
