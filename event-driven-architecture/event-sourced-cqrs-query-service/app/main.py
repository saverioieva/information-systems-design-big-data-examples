"""Composition root: start only the HTTP adapter owned by SERVICE_ROLE."""
from importlib import import_module
from app.shared.http import app, ROLE

_PARTICIPANTS = ('order', 'accounting', 'kitchen', 'delivery', 'orchestrator')
if ROLE in _PARTICIPANTS:
    app.include_router(import_module(f"app.{ROLE}.adapters.http").router)
