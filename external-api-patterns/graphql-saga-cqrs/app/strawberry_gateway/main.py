"""Code-first: Python types generate the schema; decorated methods resolve fields."""
from typing import Optional
import strawberry
from fastapi import FastAPI
from strawberry.fastapi import GraphQLRouter
from app.shared import proxy

@strawberry.type
class OrderItem:
    menu_item_id: str
    name: str
    price: float
    quantity: int

@strawberry.input
class OrderItemInput:
    menu_item_id: str
    name: str
    price: float
    quantity: int

@strawberry.type
class ServiceState:
    status: str
    version: int
    event_id: Optional[strawberry.ID] = None

@strawberry.type
class SagaState:
    status: str
    version: int
    step: str
    pivot_passed: bool
    saga_token: Optional[strawberry.ID] = None

@strawberry.type
class SourceVersion:
    source: str
    version: int

@strawberry.type
class Order:
    order_id: strawberry.ID
    consumer_id: str
    restaurant_id: str
    total: float
    status: str
    version: int
    items: list[OrderItem]
    event_id: Optional[strawberry.ID] = None
    saga_token: Optional[strawberry.ID] = None

    @strawberry.field
    async def payment(self) -> Optional[ServiceState]:
        return await service_state("accounting", self.order_id)

    @strawberry.field
    async def kitchen(self) -> Optional[ServiceState]:
        return await service_state("kitchen", self.order_id)

    @strawberry.field
    async def delivery(self) -> Optional[ServiceState]:
        return await service_state("delivery", self.order_id)

    @strawberry.field
    async def saga(self) -> Optional[SagaState]:
        data = await proxy.saga(self.order_id)
        return None if data is None else SagaState(status=data["status"], version=data["version"],
                                                   step=data["step"], pivot_passed=data["pivotPassed"],
                                                   saga_token=data.get("sagaToken"))

@strawberry.type
class OrderView:
    order_id: strawberry.ID
    consumer_id: Optional[str]
    restaurant_id: Optional[str]
    total: Optional[float]
    order_status: str
    payment_status: str
    kitchen_status: str
    delivery_status: str
    updated_at: str
    source_versions: list[SourceVersion]


def to_order(data):
    if data is None:
        return None
    return Order(order_id=data["orderId"], consumer_id=data["consumerId"],
                 restaurant_id=data["restaurantId"], total=data["total"],
                 status=data["status"], version=data["version"], event_id=data.get("eventId"),
                 saga_token=data.get("sagaToken"), items=[OrderItem(menu_item_id=i["menuItemId"], name=i["name"],
                                  price=i["price"], quantity=i["quantity"]) for i in data["items"]])


async def service_state(role, order_id):
    data = await proxy.status(role, order_id)
    return None if data is None else ServiceState(status=data["status"], version=data["version"], event_id=data.get("eventId"))

@strawberry.type
class Query:
    @strawberry.field
    async def order(self, order_id: strawberry.ID) -> Optional[Order]:
        return to_order(await proxy.order(order_id))

    @strawberry.field
    async def order_view(self, order_id: strawberry.ID, event_id: Optional[strawberry.ID] = None,
                         saga_token: Optional[strawberry.ID] = None) -> Optional[OrderView]:
        data = await proxy.order_view(order_id, event_id, saga_token)
        if data is None:
            return None
        return OrderView(order_id=data["orderId"], consumer_id=data["consumerId"],
                         restaurant_id=data["restaurantId"], total=data["total"],
                         order_status=data["orderStatus"], payment_status=data["paymentStatus"],
                         kitchen_status=data["kitchenStatus"], delivery_status=data["deliveryStatus"],
                         updated_at=data["updatedAt"],
                         source_versions=[SourceVersion(**v) for v in data["sourceVersions"]])

@strawberry.type
class Mutation:
    @strawberry.mutation
    async def create_order(self, consumer_id: str, restaurant_id: str,
                           items: list[OrderItemInput], reject_kitchen: bool = False, reject_account: bool = False,
                           reject_payment: bool = False) -> Order:
        return to_order(await proxy.create_order(consumer_id, restaurant_id,
                        [{"menuItemId": i.menu_item_id, "name": i.name,
                          "price": i.price, "quantity": i.quantity} for i in items], reject_kitchen, reject_account, reject_payment))

    @strawberry.mutation
    async def start_delivery(self, order_id: strawberry.ID) -> ServiceState:
        data = await proxy.update_delivery(order_id, "start")
        return ServiceState(status=data["status"], version=data["version"], event_id=data.get("eventId"))

    @strawberry.mutation
    async def complete_delivery(self, order_id: strawberry.ID) -> ServiceState:
        data = await proxy.update_delivery(order_id, "complete")
        return ServiceState(status=data["status"], version=data["version"], event_id=data.get("eventId"))

schema = strawberry.Schema(query=Query, mutation=Mutation)
app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
app.include_router(GraphQLRouter(schema, graphql_ide="graphiql"), prefix="/graphql")

@app.get("/health")
def health():
    return {"status": "ok"}
