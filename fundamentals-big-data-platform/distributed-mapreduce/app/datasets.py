"""Same synthetic workload as Lab 1; input is generated once per experiment."""
import random
from collections import Counter


def synthetic_documents(count, words, seed=42, vocabulary=256):
    if min(count, words, vocabulary) < 1:
        raise ValueError('dataset dimensions must be positive')
    rng = random.Random(seed)
    vocab = [f'word{i:04d}' for i in range(vocabulary)]
    for i in range(count):
        yield ' '.join(rng.choices(vocab, k=words))


def sample_documents(count=12, skew=False):
    return [('big ' * 30 + 'data' if skew else
             'big data cloud orders ' + ('big ' * (i % 3))) for i in range(count)]


def reference(documents):
    counts = Counter()
    for text in documents:
        for token in text.split():
            word = token.strip(".,;:!?\"'()").lower()
            if word:
                counts[word] += 1
    return dict(sorted(counts.items()))
