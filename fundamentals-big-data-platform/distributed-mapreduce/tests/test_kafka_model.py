import unittest
from app.datasets import synthetic_documents, sample_documents, reference
from app.model import (PARTITIONS, partition, shuffle_records, contribution_id,
                       end_records, validate_reduction, reduce_partition)


class KafkaShuffleTest(unittest.TestCase):
    def test_batch_end_markers_and_duplicate_replay(self):
        docs = sample_documents(12)
        maps, by_partition = [], [{} for _ in range(PARTITIONS)]
        for i, doc in enumerate(docs):
            records, pairs, occurrences = shuffle_records('job', i, doc)
            maps.append({'pairs': pairs, 'occurrences': occurrences})
            for p, key, record in records + records:  # simulated duplicate delivery
                self.assertEqual(p, partition(key))
                self.assertEqual(key, record['word'])
                by_partition[p].setdefault(contribution_id(record), record)
        result = {}
        for p, _, marker in end_records('job', maps):
            counts, n = reduce_partition(by_partition[p].values())
            validate_reduction(marker, n, sum(counts.values()))
            self.assertFalse(set(result) & set(counts))
            result.update(counts)
        self.assertEqual(result, {'big': 24, 'cloud': 12, 'data': 12, 'orders': 12})
        self.assertEqual([sum(m['occurrences'][p] for m in maps) for p in range(8)],
                         [0, 0, 0, 12, 12, 0, 0, 36])

    def test_incomplete_partition_rejected(self):
        _, pairs, occurrences = shuffle_records('job', 0, 'big big data')
        marker = end_records('job', [{'pairs': pairs, 'occurrences': occurrences}])[partition('big')][2]
        with self.assertRaises(RuntimeError):
            validate_reduction(marker, 1, 2)

    def test_empty_partition_and_empty_document(self):
        records, pairs, occurrences = shuffle_records('job', 0, '!?')
        self.assertEqual(records, [])
        for _, _, marker in end_records('job', [{'pairs': pairs, 'occurrences': occurrences}]):
            validate_reduction(marker, 0, 0)

    def test_reproducibility_and_exact_size(self):
        a = list(synthetic_documents(4, 1000, 42))
        self.assertEqual(a, list(synthetic_documents(4, 1000, 42)))
        self.assertNotEqual(a, list(synthetic_documents(4, 1000, 43)))
        self.assertEqual(sum(reference(a).values()), 4000)
        self.assertTrue(all(len(x.split()) == 1000 for x in a))

    def test_combiner_metrics_and_job_isolation(self):
        records, pairs, occurrences = shuffle_records('job', 0, 'Big big data.')
        self.assertEqual(sum(pairs), 2)
        self.assertEqual(sum(occurrences), 3)
        other, _, _ = shuffle_records('other', 0, 'Big big data.')
        self.assertFalse({contribution_id(r) for _, _, r in records} &
                         {contribution_id(r) for _, _, r in other})

    def test_skew(self):
        counts = reference(sample_documents(40, True))
        self.assertEqual(counts, {'big': 1200, 'data': 40})
        self.assertEqual(partition('big'), partition('data'))
