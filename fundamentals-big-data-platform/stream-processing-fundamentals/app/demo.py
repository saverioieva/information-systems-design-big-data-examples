import json
import sys
import time
from uuid import uuid4

from confluent_kafka import Producer
from app.model import sample, batch_and_tumbling_totals
from app.store import inspect
from app.console import compact_json


def publish(run, start=0, stop=8):
    p = Producer({'bootstrap.servers': 'kafka:19092', 'acks': 'all'})
    errors = []

    def delivery(err, msg):
        if err:
            errors.append(str(err))

    for i, (ts, amount) in enumerate(sample()[start:stop], start=start):
        e = {'run_id': run, 'event_id': f'E{i}', 'event_ts': ts, 'amount_cents': amount}
        p.produce('orders.events', key=run, value=json.dumps(e), on_delivery=delivery)
    if p.flush(30) or errors:
        raise SystemExit(f'Produce failed: {errors}')
    print(f'Published {stop-start} events for run {run}', flush=True)
    print('Event times (s):', [ts for ts, _ in sample()[start:stop]], flush=True)


def await_events(run, count, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        data = inspect(run)
        if len(data.get('events', [])) >= count:
            return data
        time.sleep(1)
    raise SystemExit(f'Timed out waiting for {count} events; inspect processor logs')


def assert_trace(data):
    assert len(data['events']) == 8, data
    assert data['run']['accepted'] == 7 and data['watermark'] == 27, data
    first = next(w for w in data['windows'] if w['kind'] == 'tumbling' and w['start_at'] == 0)
    assert (first['orders'], first['revenue_cents'], first['closed']) == (3, 5500, True), first


def show_windows(data):
    print(f"Received: {len(data['events'])}; accepted: {data['run']['accepted']}")
    for kind in ('tumbling', 'sliding', 'count'):
        print(f'  {kind.upper()} WINDOWS:')
        for w in data['windows']:
            if w['kind'] == kind:
                unit = 'events' if kind == 'count' else 's'
                status = 'closed' if w['closed'] else 'provisional'
                print(f"    [{w['start_at']}, {w['end_at']}) {unit}: "
                      f"{w['orders']} orders, {w['revenue_cents']} cents ({status})")


def classroom_demo():
    run = 'demo-' + uuid4().hex[:12]
    print('Run ID:', run, flush=True)
    print('=== 1. Stream: first four events ===', flush=True)
    publish(run, 0, 4)
    first = await_events(run, 4)
    assert first['run']['accepted'] == 4, first
    show_windows(first)
    print('\n=== 2. Stream: four more events ===', flush=True)
    publish(run, 4, 8)
    final = await_events(run, 8)
    assert_trace(final)
    show_windows(final)
    print('\n=== 3. Batch comparison: aggregate the accepted input after arrival ===')
    batch, streamed = batch_and_tumbling_totals(final['events'], final['windows'])
    assert batch == streamed, (batch, streamed)
    print(f'Batch result: {batch[0]} orders, {batch[1]} cents')
    print(f'Stream result (including provisional windows): {streamed[0]} orders, {streamed[1]} cents')
    print('One late event was excluded by the demo policy; overlapping sliding windows are not summed.')
    print('PASS: incremental windows agree with the batch aggregate for accepted events.')
    print(f'Inspect or replay this run: make inspect RUN={run}; make replay RUN={run}')


def main():
    mode = sys.argv[1]
    if mode == 'demo':
        classroom_demo()
        return
    if mode == 'smoke-fresh':
        run = 'smoke-' + uuid4().hex[:12]
        publish(run)
        assert_trace(await_events(run, 8))
        print('PASS: window counts and late-event policy')
        return
    run = sys.argv[2]
    if mode == 'produce':
        publish(run)
    elif mode == 'smoke':
        assert_trace(await_events(run, 8))
        print('PASS: window counts and late-event policy')
    elif mode == 'inspect':
        print(compact_json(inspect(run), width=200))
    else:
        raise SystemExit('Unknown command: ' + mode)


if __name__ == '__main__':
    main()
