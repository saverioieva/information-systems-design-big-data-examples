"""HTTP adapter owned by orchestrator service."""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from app.shared.http import ROLE, _get, _store

router = APIRouter()

@router.get("/sagas/{order_id}")
def saga(order_id: str):
    if ROLE != "orchestrator":
        raise HTTPException(status_code=404)
    state = _get("orchestrator", f"saga:{order_id}")[0]
    return {**state, "saga_token": state.get("saga_token")}
