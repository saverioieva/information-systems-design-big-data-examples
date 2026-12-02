import asyncio
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException

from app.query import query_api


def test_api_composition_makes_four_live_calls(monkeypatch):
    touched = []

    def respond(req):
        touched.append(req.url.host)
        if req.url.host == "order":
            return httpx.Response(200, json={"consumer_id": "c", "restaurant_id": "r", "total": 18,
                                             "status": "APPROVED"})
        if req.url.host == "accounting":
            return httpx.Response(200, json={"status": "AUTHORIZED"})
        return httpx.Response(200, json={"status": "CREATED" if req.url.host == "delivery" else "APPROVED"})

    original = httpx.AsyncClient
    monkeypatch.setattr(query_api.httpx, "AsyncClient", lambda **kwargs: original(
        transport=httpx.MockTransport(respond), **kwargs))
    result = asyncio.run(query_api.find_order_by_composition("order-1"))
    assert sorted(touched) == ["accounting", "delivery", "kitchen", "order"]
    assert result["order_status"] == "APPROVED"
    assert result["delivery_status"] == "CREATED"
    assert result["strategy"] == "API_COMPOSITION"


def test_api_composition_fails_if_kitchen_api_is_down(monkeypatch):
    def respond(req):
        if req.url.host == "kitchen":
            raise httpx.ConnectError("Kitchen unavailable")
        if req.url.host == "order":
            return httpx.Response(200, json={"consumer_id": "c", "restaurant_id": "r", "total": 18,
                                             "status": "APPROVED"})
        return httpx.Response(200, json={"status": "AUTHORIZED"})

    original = httpx.AsyncClient
    monkeypatch.setattr(query_api.httpx, "AsyncClient", lambda **kwargs: original(
        transport=httpx.MockTransport(respond), **kwargs))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(query_api.find_order_by_composition("order-1"))
    assert exc.value.status_code == 503
    assert "kitchen" in exc.value.detail["failures"]


def test_cqrs_uses_only_its_local_database():
    class StubReadDB:
        def find_order(self, oid):
            assert oid == "order-1"
            return {"order_id": oid, "order_status": "APPROVED", "payment_status": "AUTHORIZED",
                    "kitchen_status": "APPROVED", "source_versions": {"order": 2}}

    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(query_store=StubReadDB())))
    response = query_api.find_order_by_cqrs("order-1", request)
    assert response["strategy"] == "CQRS_PROJECTION"
    assert response["queried_services"] == []
    assert "timeline" not in response


def test_public_query_routes_focus_on_two_find_order_strategies():
    paths = {route.path for route in query_api.router.routes
             if not route.path.startswith("/internal/")}
    assert paths == {"/find-order/{order_id}/composition", "/find-order/{order_id}/cqrs"}


def test_required_event_token_is_reported_as_retryable_conflict():
    from app.query.projection_rules import ProjectionNotReady
    class StubReadDB:
        def find_order(self, oid, event_id=None):
            assert oid == "o1" and event_id == "e1"
            raise ProjectionNotReady(event_id)
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(query_store=StubReadDB())))
    with pytest.raises(HTTPException) as exc:
        query_api.find_order_by_cqrs("o1", request, event_id="e1")
    assert exc.value.status_code == 409
    assert exc.value.detail == {"code": "PROJECTION_NOT_READY", "event_id": "e1", "retryable": True}


def test_live_projection_reset_is_rejected(monkeypatch):
    monkeypatch.setenv("LAB_ADMIN_ENABLED", "1")
    with pytest.raises(HTTPException) as exc:
        query_api.reset_projection(None)
    assert exc.value.status_code == 409
    assert "make rebuild-projection" in exc.value.detail


def test_saga_token_query_reports_missing_ids_and_accepts_both():
    from app.query.projection_rules import require_events
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    class StubReadDB:
        processed = ["create"]
        outcome = None
        def find_order(self, oid, event_id=None, saga_token=None):
            require_events(self.processed, event_id, saga_token, self.outcome)
            return {"order_id": oid, "order_status": "PENDING"}
    app = FastAPI()
    app.include_router(query_api.router)
    db = app.state.query_store = StubReadDB()
    client = TestClient(app)
    url = "/find-order/o1/cqrs"
    assert client.get(url).status_code == 200
    assert client.get(url, params={"event_id": "create"}).status_code == 200
    result = client.get(url, params={"saga_token": "create"})
    assert result.status_code == 409 and result.json()["detail"]["saga_outcome_pending"]
    db.outcome = {"saga_token": "create", "status": "COMPLETED", "required_event_ids": ["create", "approve"]}
    result = client.get(url, params={"event_id": "create", "saga_token": "create"})
    assert result.status_code == 409
    assert result.json()["detail"]["missing_event_ids"] == ["approve"]
    db.processed.append("approve")
    assert client.get(url, params={"saga_token": "create"}).status_code == 200
    assert client.get(url, params={"saga_token": ""}).status_code == 422
