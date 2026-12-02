"""A separately deployed, client-specific Backend for Frontend."""
from fastapi import FastAPI, HTTPException
from app.shared.clients import BackendUnavailable, compose_order

app = FastAPI(title='Mobile BFF')


@app.get('/health')
def health():
    return {'status': 'ok'}


@app.get('/orders/{order_id}')
async def mobile_order(order_id: str):
    """Compact mobile response, tolerant of optional upstream unavailability."""
    try:
        order = await compose_order(order_id, include=('delivery', 'payment'), graceful=True)
    except BackendUnavailable as exc:
        raise HTTPException(503, detail=str(exc)) from exc
    if order is None:
        raise HTTPException(404, detail='Order not found')
    delivery = order.get('delivery') or {}
    payment = order.get('payment') or {}
    return {
        'orderId': order['orderId'],
        'status': order['status'],
        'etaMinutes': delivery.get('etaMinutes'),
        'paymentStatus': payment.get('status'),
        'warnings': order.get('warnings', []),
    }
