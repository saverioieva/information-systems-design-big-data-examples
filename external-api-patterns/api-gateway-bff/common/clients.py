"""Backend communication is separated from client-specific API projections.

The gateway makes HTTP calls; business rules remain in the backend services.
"""
import asyncio
import os
import httpx

ORDER_URL = os.getenv('ORDER_SERVICE_URL', 'http://order:8001')
KITCHEN_URL = os.getenv('KITCHEN_SERVICE_URL', 'http://kitchen:8002')
DELIVERY_URL = os.getenv('DELIVERY_SERVICE_URL', 'http://delivery:8003')
ACCOUNTING_URL = os.getenv('ACCOUNT_SERVICE_URL', 'http://accounting:8004')


class BackendUnavailable(Exception):
    """An upstream service could not be contacted or failed."""


async def fetch(client: httpx.AsyncClient, service_url: str, resource: str):
    """Return a JSON object; a missing resource is an expected None."""
    try:
        response = await client.get(f'{service_url}{resource}')
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise BackendUnavailable(f'{service_url}{resource}: {type(exc).__name__}') from exc


async def load_order(order_id: str):
    async with httpx.AsyncClient(timeout=2.0) as client:
        return await fetch(client, ORDER_URL, f'/orders/{order_id}')


async def compose_order(order_id: str, *, include=('kitchen', 'delivery', 'payment'), graceful=False):
    """Compose selected backend resources in parallel.

    This is request-time API Composition, not CQRS or a materialized view.
    """
    paths = {
        'kitchen': (KITCHEN_URL, f'/tickets/{order_id}'),
        'delivery': (DELIVERY_URL, f'/deliveries/{order_id}'),
        'payment': (ACCOUNTING_URL, f'/payments/{order_id}'),
    }
    async with httpx.AsyncClient(timeout=2.0) as client:
        order = await fetch(client, ORDER_URL, f'/orders/{order_id}')
        if order is None:
            return None
        results = await asyncio.gather(
            *(fetch(client, *paths[name]) for name in include),
            return_exceptions=True,
        )
    enriched = dict(order)
    warnings = []
    for key, result in zip(include, results):
        if isinstance(result, Exception):
            if not graceful:
                raise BackendUnavailable(f'{key} upstream unavailable') from result
            enriched[key] = None
            warnings.append(f'{key} temporarily unavailable')
        else:
            enriched[key] = result
    if warnings:
        enriched['warnings'] = warnings
    return enriched
