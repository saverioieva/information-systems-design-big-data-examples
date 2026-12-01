"""Exercise the two GraphQL gateways with the same GraphQL operations."""
import json
import time
import urllib.error
import urllib.request

GATEWAYS = {
    "Strawberry (code-first)": "http://localhost:9006/graphql",
    "Ariadne (schema-first)": "http://localhost:9106/graphql",
}
SINGLE = '''query { order(orderId:"1001") {
  orderId status items { sku qty }
  kitchen { status chef }
  delivery { status etaMinutes }
  payment { status amount }
} }'''
ALIASES = '''query {
  first: order(orderId:"1001") { orderId status payment { amount } }
  second: order(orderId:"1002") { orderId status payment { amount } }
}'''
MUTATION = '''mutation {
  createOrder(items:[{sku:"PIZZA_MARGHERITA",qty:1}]) {
    orderId status items { sku qty } kitchen { status }
  }
}'''


def graphql(url, query, attempts=15):
    body = json.dumps({"query": query}).encode("utf-8")
    for i in range(attempts):
        try:
            request = urllib.request.Request(url, data=body, headers={"Content-Type":"application/json"})
            with urllib.request.urlopen(request, timeout=5) as response:
                result = json.load(response)
            if result.get("errors"):
                raise RuntimeError(f"GraphQL returned errors: {result['errors']}")
            return result["data"]
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            if i == attempts - 1:
                raise RuntimeError(f"Cannot reach {url}. Run make up first.") from exc
            time.sleep(1)


def main():
    outputs = {}
    for name, url in GATEWAYS.items():
        print(f"\n=== {name} ===")
        one = graphql(url, SINGLE)
        two = graphql(url, ALIASES)
        assert one["order"]["orderId"] == "1001"
        assert one["order"]["kitchen"]["chef"] == "Mario"
        assert one["order"]["delivery"]["etaMinutes"] == 25
        assert two["first"]["orderId"] == "1001"
        assert two["second"]["orderId"] == "1002"
        print("1. Nested query: four backing services combined into one response")
        print(json.dumps(one, indent=2))
        print("2. Aliases: two independent orders in one query")
        print(json.dumps(two, indent=2))
        outputs[name] = (one, two)
    results = list(outputs.values())
    assert results[0] == results[1], "The gateways returned different data for the same queries."
    print("\nPASS: Strawberry and Ariadne return the same data.")
    for name, url in GATEWAYS.items():
        created = graphql(url, MUTATION)["createOrder"]
        assert created["items"] == [{"sku":"PIZZA_MARGHERITA", "qty":1}]
        assert created["kitchen"] is None, "New orders have no kitchen ticket in this demo."
        print(f"3. {name} created order {created['orderId']}; kitchen is null (not yet provisioned).")
    print("PASS: mutations delegate to Order Service; both examples work.")


if __name__ == "__main__":
    main()
