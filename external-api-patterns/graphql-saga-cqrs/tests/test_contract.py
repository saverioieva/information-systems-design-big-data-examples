"""Exercise both real GraphQL executors with a mocked HTTP backend (no Docker)."""
import asyncio
import json
from graphql import graphql
import httpx
import pytest
from app.ariadne_gateway import main as ariadne_gateway
from app.strawberry_gateway import main as strawberry_gateway
from app.shared import proxy


@pytest.fixture(params=["strawberry", "ariadne"])
def execute(request):
    def run(operation, variables=None):
        if request.param == "strawberry":
            return asyncio.run(strawberry_gateway.schema.execute(operation, variable_values=variables))
        return asyncio.run(graphql(ariadne_gateway.schema, operation, variable_values=variables))
    return run


ORDER = {"order_id": "o1", "consumer_id": "c", "restaurant_id": "r", "total": 18.0,
         "status": "APPROVED", "version": 2,
         "items": [{"menu_item_id": "pizza", "name": "Pizza", "price": 18.0, "quantity": 1}]}


@pytest.fixture
def backend(monkeypatch):
    requests = []
    def respond(req):
        role = req.url.host
        requests.append((role, req.method, req.url.path))
        if role == "order":
            if req.method == "POST":
                assert json.loads(req.content)["items"][0]["menu_item_id"] == "pizza"
                assert json.loads(req.content)["reject_kitchen"] is True
                assert json.loads(req.content)["reject_account"] is True
                assert json.loads(req.content)["reject_payment"] is True
                return httpx.Response(201, json={**ORDER, "status": "PENDING", "version": 1, "event_id": "e1", "saga_token": "e1"})
            return httpx.Response(200, json=ORDER)
        if role == "accounting":
            return httpx.Response(200, json={"status": "AUTHORIZED", "version": 2})
        if role == "kitchen":
            return httpx.Response(200, json={"status": "APPROVED", "version": 2})
        if role == "delivery":
            if req.url.path.endswith("/start"):
                return httpx.Response(200, json={"status": "STARTED", "version": 2})
            if req.url.path.endswith("/complete"):
                return httpx.Response(200, json={"status": "COMPLETED", "version": 3})
            return httpx.Response(200, json={"status": "CREATED", "version": 1})
        if role == "orchestrator":
            return httpx.Response(200, json={"status": "COMPLETED", "version": 14, "step": "DONE", "pivot_passed": True, "saga_token": "e1"})
        if role == "history":
            return httpx.Response(200, json={"order_id": "o1", "consumer_id": "c", "restaurant_id": "r",
                 "total": 18.0, "order_status": "APPROVED", "payment_status": "AUTHORIZED",
                 "kitchen_status": "APPROVED", "delivery_status": "CREATED", "updated_at": "2026-01-01",
                 "source_versions": {"order": 2, "accounting": 2, "kitchen": 2, "delivery": 1}})
        raise AssertionError(role)
    original = httpx.AsyncClient
    monkeypatch.setattr(proxy.httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    return requests


def test_minimal_selection(execute, backend):
    result = execute('query Q($id: ID!) {order(orderId:$id){orderId status}}', {"id":"o1"})
    assert result.errors is None
    assert result.data == {"order":{"orderId":"o1", "status":"APPROVED"}}
    assert backend == [("order", "GET", "/orders/o1")]


def test_nested_selection(execute, backend):
    result = execute('{order(orderId:"o1"){items{menuItemId quantity} payment{status} kitchen{status} delivery{status} saga{status step pivotPassed}}}')
    assert result.errors is None
    assert result.data["order"]["delivery"]["status"] == "CREATED"
    assert result.data["order"]["saga"] == {"status":"COMPLETED", "step":"DONE", "pivotPassed":True}
    assert sorted(x[0] for x in backend) == ["accounting", "delivery", "kitchen", "orchestrator", "order"]


def test_projection(execute, backend):
    result = execute('{orderView(orderId:"o1"){orderStatus deliveryStatus sourceVersions{source version}}}')
    assert result.errors is None
    assert result.data["orderView"]["deliveryStatus"] == "CREATED"
    assert backend == [("history", "GET", "/find-order/o1/cqrs")]


def test_mutations(execute, backend):
    result = execute('''mutation {createOrder(consumerId:"c", restaurantId:"r", rejectKitchen:true, rejectAccount:true, rejectPayment:true,
        items:[{menuItemId:"pizza",name:"Pizza",price:18,quantity:1}]){orderId status eventId sagaToken}}''')
    assert result.errors is None
    assert result.data["createOrder"]["status"] == "PENDING"
    assert result.data["createOrder"]["eventId"] == result.data["createOrder"]["sagaToken"] == "e1"
    for op, status in [("startDelivery", "STARTED"), ("completeDelivery", "COMPLETED")]:
        result = execute(f'mutation {{{op}(orderId:"o1"){{status version}}}}')
        assert result.errors is None
        assert result.data[op]["status"] == status
    assert [r[:2] for r in backend] == [("order","POST"), ("delivery","POST"), ("delivery","POST")]


def test_aliases(execute, backend):
    result = execute('{a:order(orderId:"o1"){status} b:order(orderId:"o1"){status}}')
    assert result.errors is None
    assert len(backend) == 2


def test_partial_failure(execute, monkeypatch):
    async def order(_):
        return proxy.order_shape(ORDER)
    async def status(role, oid):
        if role == "kitchen":
            from graphql import GraphQLError
            raise GraphQLError("kitchen unavailable")
        return {"status": "CREATED", "version": 1}
    monkeypatch.setattr(proxy, "order", order)
    monkeypatch.setattr(proxy, "status", status)
    result = execute('{order(orderId:"o1"){status kitchen{status} delivery{status}}}')
    assert result.errors and result.errors[0].path == ["order", "kitchen"]
    assert result.data["order"] == {"status":"APPROVED", "kitchen":None, "delivery":{"status":"CREATED"}}


def test_schema_contract_parity():
    def signatures(schema):
        result = {}
        for name in ("OrderItem", "OrderItemInput", "ServiceState", "SagaState", "SourceVersion", "Order", "OrderView", "Query", "Mutation"):
            t = schema.get_type(name)
            result[name] = {field: (str(f.type), {a: (str(arg.type), arg.default_value)
                                                 for a, arg in getattr(f, "args", {}).items()})
                            for field, f in t.fields.items()}
        return result
    assert signatures(strawberry_gateway.schema._schema) == signatures(ariadne_gateway.schema)


def test_projection_token_error(execute, monkeypatch):
    def respond(req):
        assert req.url.host == "history" and req.url.params["event_id"] == "e1"
        return httpx.Response(409, json={"detail": {"code": "PROJECTION_NOT_READY", "event_id": "e1", "retryable": True}})
    original = httpx.AsyncClient
    monkeypatch.setattr(proxy.httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    result = execute('{orderView(orderId:"o1", eventId:"e1"){orderStatus}}')
    assert result.data == {"orderView": None}
    assert result.errors[0].extensions["code"] == "PROJECTION_NOT_READY"
    assert result.errors[0].extensions["eventId"] == "e1"


def test_saga_token_exposed(execute, backend):
    result = execute('{order(orderId:"o1"){saga{status sagaToken}}}')
    assert result.errors is None
    assert result.data["order"]["saga"]["sagaToken"] == "e1"


def test_combined_tokens_forwarded_and_missing_ids_exposed(execute, monkeypatch):
    def respond(req):
        assert req.url.host == "history"
        assert req.url.params["event_id"] == "e1"
        assert req.url.params["saga_token"] == "e1"
        return httpx.Response(409, json={"detail": {"code": "PROJECTION_NOT_READY", "event_id": "e1",
            "saga_token": "e1", "missing_event_ids": ["e2"], "retryable": True}})
    original = httpx.AsyncClient
    monkeypatch.setattr(proxy.httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    result = execute('{orderView(orderId:"o1", eventId:"e1", sagaToken:"e1"){orderStatus}}')
    assert result.data == {"orderView": None}
    assert result.errors[0].extensions["missingEventIds"] == ["e2"]
    assert result.errors[0].extensions["sagaToken"] == "e1"
    result = execute('{orderView(orderId:"o1", sagaToken:""){orderStatus}}')
    assert result.errors[0].extensions["code"] == "BAD_USER_INPUT"
