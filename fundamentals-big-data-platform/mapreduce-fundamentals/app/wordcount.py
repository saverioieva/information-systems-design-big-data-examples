from collections import Counter, defaultdict

def map_fn(key, value):
    pairs = []
    for token in value.split():
        word = token.strip(".,;:!?\"'()").lower()
        if word:
            pairs.append((word, 1))
    return pairs

def combine(pairs):
    counts = Counter()
    for k, v in pairs:
        counts[k] += v
    return sorted(counts.items())

def shuffle(pairs):
    groups = defaultdict(list)
    for k, v in pairs:
        groups[k].append(v)
    return dict(sorted(groups.items()))

def reduce_fn(key, values):
    return key, sum(values)

def run(documents, use_combiner=False):
    raw = [map_fn(d['name'], d['content']) for d in documents]
    local = [combine(p) if use_combiner else p for p in raw]
    intermediate = [p for part in local for p in part]
    groups = shuffle(intermediate)
    result = dict(sorted((reduce_fn(k, v) for k, v in groups.items()), key=lambda x: (-x[1], x[0])))
    return {'mapped': raw, 'intermediate': intermediate, 'groups': groups, 'result': result,
            'raw_pairs': sum(map(len, raw)), 'shuffled_pairs': len(intermediate)}
