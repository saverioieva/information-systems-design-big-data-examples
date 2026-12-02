"""An API Gateway: routing and server-side HTTP composition."""
from fastapi import FastAPI, HTTPException
from app.shared.clients import BackendUnavailable, compose_order, load_order

app = FastAPI(title='External API Gateway: routing and composition')


@app.get('/health')
def health():
    return {'status': 'ok'}


@app.get('/orders/{order_id}')
async def route_order(order_id: str):
    """Request routing: one client path maps to one backend path."""
    try:
        order = await load_order(order_id)
    except BackendUnavailable as exc:
        raise HTTPException(503, detail=str(exc)) from exc
    if order is None:
        raise HTTPException(404, detail='Order not found')
    return order


@app.get('/order-details/{order_id}')
async def compose_details(order_id: str):
    """Strict API Composition; one failed dependency makes the request fail."""
    try:
        order = await compose_order(order_id)
    except BackendUnavailable as exc:
        raise HTTPException(503, detail=str(exc)) from exc
    if order is None:
        raise HTTPException(404, detail='Order not found')
    return order
