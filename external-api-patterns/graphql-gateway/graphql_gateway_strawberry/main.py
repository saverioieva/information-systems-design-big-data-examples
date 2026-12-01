import os
import asyncio
from typing import List, Optional

import httpx
from fastapi import FastAPI
import strawberry
from strawberry.fastapi import GraphQLRouter

ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://order-service:8001")
KITCHEN_SERVICE_URL = os.getenv("KITCHEN_SERVICE_URL", "http://kitchen-service:8002")
DELIVERY_SERVICE_URL = os.getenv("DELIVERY_SERVICE_URL", "http://delivery-service:8003")
ACCOUNT_SERVICE_URL = os.getenv("ACCOUNT_SERVICE_URL", "http://account-service:8004")


@strawberry.type
class OrderItem:
    sku: str
    qty: int


@strawberry.type
class KitchenTicket:
    ticketId: str
    status: str
    station: Optional[str]
    chef: Optional[str]


@strawberry.type
class Delivery:
    deliveryId: str
    address: str
    status: str
    etaMinutes: Optional[int]
    rider: Optional[str]


@strawberry.type
class Payment:
    paymentId: str
    amount: float
    currency: str
    method: str
    status: str


@strawberry.type
class Order:
    orderId: str
    status: str
    items: List[OrderItem]

    @strawberry.field
    async def kitchen(self) -> Optional[KitchenTicket]:
        # Field-level resolver that calls the kitchen service
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{KITCHEN_SERVICE_URL}/tickets/{self.orderId}", timeout=1.0
            )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json()
        return KitchenTicket(
            ticketId=data["ticketId"],
            status=data["status"],
            station=data.get("station"),
            chef=data.get("chef"),
        )

    @strawberry.field
    async def delivery(self) -> Optional[Delivery]:
        # Field-level resolver that calls the delivery service
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{DELIVERY_SERVICE_URL}/deliveries/{self.orderId}", timeout=1.0
            )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json()
        return Delivery(
            deliveryId=data["deliveryId"],
            address=data["address"],
            status=data["status"],
            etaMinutes=data.get("etaMinutes"),
            rider=data.get("rider"),
        )

    @strawberry.field
    async def payment(self) -> Optional[Payment]:
        # Field-level resolver that calls the account service
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{ACCOUNT_SERVICE_URL}/payments/{self.orderId}", timeout=1.0
            )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json()
        return Payment(
            paymentId=data["paymentId"],
            amount=data["amount"],
            currency=data["currency"],
            method=data["method"],
            status=data["status"],
        )


# Input type for the mutation
@strawberry.input
class OrderItemInput:
    sku: str
    qty: int


@strawberry.type
class Query:
    @strawberry.field
    async def order(self, orderId: str) -> Optional[Order]:
        # Top-level resolver for a single order
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{ORDER_SERVICE_URL}/orders/{orderId}", timeout=1.0
            )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json()
        items = [OrderItem(sku=i["sku"], qty=i["qty"]) for i in data.get("items", [])]
        return Order(orderId=data["orderId"], status=data["status"], items=items)

    @strawberry.field
    async def orders(self, orderIds: List[str]) -> List[Order]:
        # Batch query that fetches multiple orders in parallel
        async with httpx.AsyncClient() as client:
            tasks = [
                client.get(f"{ORDER_SERVICE_URL}/orders/{oid}", timeout=1.0)
                for oid in orderIds
            ]
            responses = await asyncio.gather(*tasks, return_exceptions=True)

        result: List[Order] = []
        for resp in responses:
            if isinstance(resp, Exception):
                continue
            if resp.status_code == 404:
                continue
            resp.raise_for_status()
            data = resp.json()
            items = [
                OrderItem(sku=i["sku"], qty=i["qty"])
                for i in data.get("items", [])
            ]
            result.append(
                Order(orderId=data["orderId"], status=data["status"], items=items)
            )
        return result


@strawberry.type
class Mutation:
    @strawberry.mutation
    async def createOrder(self, items: List[OrderItemInput]) -> Order:
        """
        Mutation that creates a new order by calling the Order Service.
        """
        payload = {
            "items": [{"sku": i.sku, "qty": i.qty} for i in items]
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{ORDER_SERVICE_URL}/orders",
                json=payload,
                timeout=1.0,
            )
        resp.raise_for_status()
        data = resp.json()

        created_items = [
            OrderItem(sku=i["sku"], qty=i["qty"]) for i in data.get("items", [])
        ]
        return Order(orderId=data["orderId"], status=data["status"], items=created_items)


schema = strawberry.Schema(query=Query, mutation=Mutation)
graphql_app = GraphQLRouter(schema, graphql_ide="graphiql")

# GraphQL IDE lives at /graphql; REST OpenAPI is disabled on this gateway.
app = FastAPI(
    title="GraphQL Order Gateway (Strawberry)",
    openapi_url=None,
    docs_url=None,
    redoc_url=None,
)

app.include_router(graphql_app, prefix="/graphql")
