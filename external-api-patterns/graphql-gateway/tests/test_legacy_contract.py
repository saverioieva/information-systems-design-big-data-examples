"""Contract checks that require only the Python standard library."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ExampleContractTests(unittest.TestCase):
    def test_graphql_schema_declares_demo_operations(self):
        schema = (ROOT / 'app' / 'graphql_gateway_ariadne' / 'graphql.schema').read_text()
        for field in ('order(orderId: ID!)', 'orders(orderIds: [ID!]!)', 'createOrder(items: [OrderItemInput!]!)', 'kitchen: KitchenTicket', 'payment: Payment'):
            self.assertIn(field, schema)

    def test_both_gateways_share_the_same_backends(self):
        compose = (ROOT/'docker-compose.yml').read_text()
        self.assertIn('strawberry:', compose)
        self.assertIn('ariadne:', compose)
        self.assertIn('ports: ["9006:9000"]', compose)
        self.assertIn('ports: ["9106:9000"]', compose)
        self.assertIn('environment: *service_urls', compose)

    def test_strawberry_mutation_and_nested_fields_present(self):
        code = (ROOT/'app'/'graphql_gateway_strawberry'/'main.py').read_text()
        self.assertIn('@strawberry.mutation', code)
        self.assertIn('async def createOrder(', code)
        self.assertIn('async def kitchen(', code)
        self.assertIn('async def delivery(', code)

    def test_ariadne_schema_file_is_in_container_build(self):
        dockerfile = (ROOT/'app'/'graphql_gateway_ariadne'/'Dockerfile').read_text()
        self.assertIn('COPY . .', dockerfile)
        source = (ROOT/'app'/'graphql_gateway_ariadne'/'main.py').read_text()
        self.assertIn('load_schema_from_path("graphql.schema")', source)


if __name__ == '__main__':
    unittest.main()
