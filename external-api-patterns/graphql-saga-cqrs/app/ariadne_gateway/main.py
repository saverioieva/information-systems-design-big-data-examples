"""Schema-first: SDL plus explicit bindings for root and nested fields."""
from pathlib import Path
from ariadne import QueryType, MutationType, ObjectType, load_schema_from_path, make_executable_schema
from ariadne.asgi import GraphQL
from fastapi import FastAPI
from app.shared import proxy

query = QueryType()
mutation = MutationType()
order_type = ObjectType("Order")

@query.field("order")
async def resolve_order(*_, orderId):
    return await proxy.order(orderId)

@query.field("orderView")
async def resolve_order_view(*_, orderId, eventId=None, sagaToken=None):
    return await proxy.order_view(orderId, eventId, sagaToken)

@order_type.field("payment")
async def resolve_payment(parent, info):
    return await proxy.status("accounting", parent["orderId"])

@order_type.field("kitchen")
async def resolve_kitchen(parent, info):
    return await proxy.status("kitchen", parent["orderId"])

@order_type.field("delivery")
async def resolve_delivery(parent, info):
    return await proxy.status("delivery", parent["orderId"])

@order_type.field("saga")
async def resolve_saga(parent, info):
    return await proxy.saga(parent["orderId"])

@mutation.field("createOrder")
async def create_order(*_, consumerId, restaurantId, items, rejectKitchen=False, rejectAccount=False, rejectPayment=False):
    return await proxy.create_order(consumerId, restaurantId, items, rejectKitchen, rejectAccount, rejectPayment)

@mutation.field("startDelivery")
async def start_delivery(*_, orderId):
    return await proxy.update_delivery(orderId, "start")

@mutation.field("completeDelivery")
async def complete_delivery(*_, orderId):
    return await proxy.update_delivery(orderId, "complete")

schema = make_executable_schema(load_schema_from_path(str(Path(__file__).with_name("schema.graphql"))),
                                query, mutation, order_type)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
graphql = GraphQL(schema)
app.add_route("/graphql", graphql.handle_request, methods=["GET", "POST"])

@app.get("/health")
def health():
    return {"status": "ok"}
