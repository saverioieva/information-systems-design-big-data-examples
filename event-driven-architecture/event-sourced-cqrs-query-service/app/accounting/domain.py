"""Accounting owns its commands and event application rules."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from app.shared.contracts import Decision

@dataclass(frozen=True)
class ValidateAccount:
    order_id: str
    context: dict[str, Any]

@dataclass(frozen=True)
class AuthorizeAccount:
    order_id: str
    amount: float
    reject: bool = False

def apply_event(state: dict[str, Any], kind: str, data: dict[str, Any]) -> dict[str, Any]:
    if kind in ("AccountValidated", "AccountValidationFailed"):
        state.update(order_id=data["order_id"], status="VALIDATED" if kind == "AccountValidated" else "INVALID")
    elif kind == "AccountAuthorizationFailed":
        state["status"] = "DECLINED"
    elif kind == "AccountAuthorized":
        state.update(order_id=data["order_id"], authorized_amount=data["amount"], status="AUTHORIZED")
    elif kind == "AuthorizationVoided":
        state["status"] = "VOIDED"
    return state


def process(command, state: dict[str, Any]) -> Decision:
    result = Decision()
    oid = command.order_id
    if isinstance(command, ValidateAccount):
        if not state["exists"]:
            data = {key: command.context[key] for key in (
                "consumer_id", "restaurant_id", "total", "reject", "reject_account", "reject_payment"
            ) if key in command.context}
            data["order_id"] = oid
            # Teaching stub: a deterministic validation outcome, not a real account lookup.
            result.events.append(("AccountValidationFailed" if data.get("reject_account") else "AccountValidated", data))
    elif isinstance(command, AuthorizeAccount):
        if command.amount <= 0:
            raise ValueError("Authorization amount must be positive")
        if state.get("status") == "VALIDATED":
            result.events.append(("AccountAuthorizationFailed" if command.reject else "AccountAuthorized",
                                  {"order_id": oid, "amount": command.amount}))
        elif state.get("status") not in ("AUTHORIZED", "DECLINED"):
            raise ValueError("Account must be validated before authorization")
    else:
        raise TypeError(f"Unknown aggregate command: {type(command).__name__}")
    return result
