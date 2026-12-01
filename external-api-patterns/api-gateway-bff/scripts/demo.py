"""Run the routing, composition and BFF demonstrations over HTTP."""
import argparse
import json
import time
import urllib.error
import urllib.request

GATEWAY = 'http://localhost:9206'
MOBILE = 'http://localhost:9207'
WEB = 'http://localhost:9208'


def get(url, attempts=15):
    for i in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=4) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read().decode())
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if i == attempts - 1:
                raise RuntimeError(f'Cannot reach {url}. Run make up first.') from error
            time.sleep(1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--failure', action='store_true')
    args = parser.parse_args()

    if args.failure:
        print('Kitchen stopped: compare strict composition with Mobile BFF.')
        gateway_status, _ = get(f'{GATEWAY}/order-details/1001')
        web_status, _ = get(f'{WEB}/orders/1001')
        mobile_status, mobile = get(f'{MOBILE}/orders/1001')
        assert gateway_status == web_status == 503
        assert mobile_status == 200 and mobile['orderId'] == '1001'
        print('Gateway composition: HTTP 503; Browser BFF: HTTP 503; Mobile BFF: HTTP 200')
        print(json.dumps(mobile, indent=2))
        print('PASS: Mobile BFF does not require the Kitchen Service.')
        return

    for name, url in (
        ('Request routing', f'{GATEWAY}/orders/1001'),
        ('API Composition', f'{GATEWAY}/order-details/1001'),
        ('Mobile BFF', f'{MOBILE}/orders/1001'),
        ('Browser BFF', f'{WEB}/orders/1001'),
    ):
        status, data = get(url)
        assert status == 200, (name, status, data)
        assert data['orderId'] == '1001'
        print(f'\n=== {name} ===')
        print(json.dumps(data, indent=2))
        if name == 'Request routing':
            assert 'kitchen' not in data
        if name == 'API Composition':
            assert data['kitchen']['status'] == 'IN_PREP'
            assert data['payment']['amount'] == 21.5
        if name == 'Mobile BFF':
            assert 'items' not in data and data['etaMinutes'] == 25
        if name == 'Browser BFF':
            assert 'items' in data and 'kitchen' in data
    print('\nPASS: routed, composed and client-specific APIs returned the expected shapes.')


if __name__ == '__main__':
    main()
