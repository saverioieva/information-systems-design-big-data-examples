import asyncio
import unittest
from unittest.mock import patch
import httpx
from app.shared import clients


class ApiCompositionTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

    def mocked_transport(self, *, kitchen_fails=False):
        def handler(request):
            path = request.url.path
            self.calls.append(path)
            if kitchen_fails and path.startswith('/tickets/'):
                raise httpx.ConnectError('kitchen is down', request=request)
            data = {
                '/orders/1001': {'orderId': '1001', 'status': 'CONFIRMED', 'items': []},
                '/tickets/1001': {'status': 'IN_PREP'},
                '/deliveries/1001': {'etaMinutes': 25},
                '/payments/1001': {'status': 'PAID'},
            }.get(path)
            if data is None:
                return httpx.Response(404, json={'detail':'Not found'})
            return httpx.Response(200, json=data)
        return httpx.MockTransport(handler)

    def run_with(self, coro, *, kitchen_fails=False):
        original = httpx.AsyncClient
        transport = self.mocked_transport(kitchen_fails=kitchen_fails)
        def factory(**kwargs):
            return original(transport=transport, **kwargs)
        with patch.object(clients.httpx, 'AsyncClient', factory):
            return asyncio.run(coro)

    def test_composition_loads_three_optional_services(self):
        data = self.run_with(clients.compose_order('1001'))
        self.assertEqual(data['kitchen']['status'], 'IN_PREP')
        self.assertEqual(data['payment']['status'], 'PAID')
        self.assertEqual(len(self.calls), 4)

    def test_mobile_can_avoid_kitchen_entirely(self):
        data = self.run_with(clients.compose_order('1001', include=('delivery','payment'), graceful=True), kitchen_fails=True)
        self.assertEqual(data['delivery']['etaMinutes'], 25)
        self.assertEqual(len(self.calls), 3)
        self.assertNotIn('/tickets/1001', self.calls)

    def test_strict_composition_propagates_upstream_outage(self):
        with self.assertRaises(clients.BackendUnavailable):
            self.run_with(clients.compose_order('1001'), kitchen_fails=True)

    def test_missing_order_is_not_503(self):
        self.assertIsNone(self.run_with(clients.compose_order('unknown')))

    def test_optional_upstream_can_degrade(self):
        data = self.run_with(clients.compose_order('1001', graceful=True), kitchen_fails=True)
        self.assertIsNone(data['kitchen'])
        self.assertIn('kitchen temporarily unavailable', data['warnings'])


if __name__ == '__main__':
    unittest.main()
