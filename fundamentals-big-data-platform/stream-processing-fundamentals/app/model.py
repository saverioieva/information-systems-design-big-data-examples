SIZE=10
STEP=5
LATENESS=5
COUNT_SIZE=3

def assignments(ts, seq):
    result=[('tumbling',ts//SIZE*SIZE,ts//SIZE*SIZE+SIZE)]
    latest=ts//STEP*STEP
    result.extend(('sliding',s,s+SIZE) for s in (latest-STEP,latest) if s>=0 and s<=ts<s+SIZE)
    start=(seq-1)//COUNT_SIZE*COUNT_SIZE+1
    result.append(('count',start,start+COUNT_SIZE))
    return result

def late(ts,max_ts):return max_ts is not None and ts<max_ts-LATENESS

def sample():return [(1,1200),(3,1800),(12,1000),(9,2500),(22,2000),(2,9999),(25,3500),(32,2000)]


def batch_and_tumbling_totals(events, windows):
    """Compare only accepted events and disjoint time windows, not overlapping windows."""
    accepted = [e for e in events if not e['late']]
    tumbling = [w for w in windows if w['kind'] == 'tumbling']
    return ((len(accepted), sum(e['amount_cents'] for e in accepted)),
            (sum(w['orders'] for w in tumbling), sum(w['revenue_cents'] for w in tumbling)))
