"""Synthetic FTGO records and shared warehouse transformation."""
from collections import Counter
from datetime import date, timedelta
from random import Random

CUISINES = ('Italian', 'Japanese', 'Mediterranean')
SEGMENTS = ('regular', 'premium')


def generate(n, profile='compact'):
    """Keep the six-order walkthrough stable; use richer dimensions for OLAP."""
    if profile not in ('compact', 'olap'):
        raise ValueError(f'Unknown dataset profile: {profile}')
    rng = Random(42)
    first = None
    for i in range(n):
        if profile == 'olap':
            # Independent dimensions, deterministic seed and stable dimension attributes.
            rid = rng.randrange(12)
            cid = rng.randrange(1000)
            day = date(2026, 1, 1) + timedelta(days=rng.randrange(90))
        else:
            rid, cid = i % 3, i % 10
            day = date(2026, 1, i % 5 + 1)
        record = {
            'type': 'order', 'order_id': f'O{i:05}',
            'restaurant': {'id': f'R{rid}', 'name': f'Restaurant {rid}',
                           'cuisine': CUISINES[rid % len(CUISINES)]},
            'customer_id': f'C{cid}', 'customer_segment': SEGMENTS[cid % 2],
            'day': day.isoformat(),
            'amount_cents': 1000 + 100 * (i % 7),
            'delivery_minutes': 15 + i % 40, 'source': 'FTGO',
        }
        if i == 0:
            first = record
        yield record
    yield {'type': 'order', 'order_id': 'invalid', 'amount_cents': -1}
    if first is not None:
        yield first
    yield {'type': 'system_log', 'message': 'kitchen healthy'}


def transform(records):
    rows = {}
    restaurants, customers = {}, {}
    quality = Counter({k: 0 for k in ('accepted', 'duplicate', 'invalid', 'non_order')})
    for r in records:
        if not isinstance(r, dict):
            quality['invalid'] += 1
            continue
        if r.get('type') != 'order':
            quality['non_order'] += 1
            continue
        try:
            vals = (r['order_id'], r['restaurant']['id'], r['restaurant']['name'],
                    r['customer_id'], date.fromisoformat(r['day']),
                    r['amount_cents'], r['delivery_minutes'],
                    r['restaurant']['cuisine'], r['customer_segment'])
            if any(not isinstance(x, str) or not x.strip() for x in (*vals[:4], *vals[7:])):
                raise ValueError('missing text attribute')
            if not date(1970, 1, 1) <= vals[4] <= date(2149, 6, 6):
                raise ValueError('date outside common database range')
            if any(type(x) is not int or not 0 <= x <= 2_147_483_647 for x in vals[5:7]):
                raise ValueError('invalid integer measure')
            if vals[0] in rows:
                quality['duplicate'] += 1
                continue
            # This simple snapshot has one description per dimension key.
            if restaurants.get(vals[1], (vals[2], vals[7])) != (vals[2], vals[7]):
                raise ValueError('conflicting restaurant attributes')
            if customers.get(vals[3], vals[8]) != vals[8]:
                raise ValueError('conflicting customer attributes')
        except (KeyError, ValueError, TypeError):
            quality['invalid'] += 1
            continue
        restaurants[vals[1]] = (vals[2], vals[7])
        customers[vals[3]] = vals[8]
        rows[vals[0]] = vals
        quality['accepted'] += 1
    return list(rows.values()), dict(quality)


# Dimension natural keys are sufficient for this static classroom snapshot.
COLUMNS = {
    'dim_date': ('day', 'year', 'month', 'day_of_month'),
    'dim_restaurant': ('restaurant_id', 'restaurant_name', 'cuisine'),
    'dim_customer': ('customer_id', 'segment'),
    'fact_orders': ('order_id', 'day', 'restaurant_id', 'customer_id',
                    'amount_cents', 'delivery_minutes'),
    'quality': ('reason', 'total'),
}


def star_schema(rows, quality):
    """Produce identical dimension and fact rows for both target engines."""
    dates, restaurants, customers, facts = {}, {}, {}, []
    for order, rid, name, cid, day, amount, minutes, cuisine, segment in rows:
        dates[day] = (day, day.year, day.month, day.day)
        restaurants[rid] = (rid, name, cuisine)
        customers[cid] = (cid, segment)
        facts.append((order, day, rid, cid, amount, minutes))
    return {
        'dim_date': sorted(dates.values()),
        'dim_restaurant': sorted(restaurants.values()),
        'dim_customer': sorted(customers.values()),
        'fact_orders': sorted(facts),
        'quality': sorted(quality.items()),
    }
