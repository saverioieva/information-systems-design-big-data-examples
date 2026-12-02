"""A separately deployed BFF exposing a richer browser-oriented view."""
from fastapi import FastAPI, HTTPException
from app.shared.clients import BackendUnavailable, compose_order

app = FastAPI(title='Browser BFF')


@app.get('/health')
def health():
    return {'status': 'ok'}


@app.get('/orders/{order_id}')
async def browser_order(order_id: str):
    try:
        order = await compose_order(order_id, include=('kitchen', 'delivery', 'payment'))
    except BackendUnavailable as exc:
        raise HTTPException(503, detail=str(exc)) from exc
    if order is None:
        raise HTTPException(404, detail='Order not found')
    return order
