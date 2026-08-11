from __future__ import annotations

from rdhpre.paillier import generate_keypair
from ami.batched_benchmark import run_ingestion_batch, run_online_batch


def test_ingestion_batch_emits_requested_measurements():
    public, _ = generate_keypair(1024)
    rows = run_ingestion_batch(
        public,
        values=[100, 200, 300],
        bit_size=1024,
        window='15min',
        batch_index=2,
        repetitions=3,
        warmups=1,
    )
    assert len(rows) == 3
    assert {row['repetition'] for row in rows} == {6, 7, 8}
    assert all(row['latency_ms'] > 0 for row in rows)


def test_online_batch_is_correct_and_reports_four_components():
    public, _ = generate_keypair(1024)
    measurements, correctness = run_online_batch(
        public,
        encoded_pool=[100, 200, 300, 400],
        population=8,
        bit_size=1024,
        batch_index=1,
        repetitions=2,
        warmups=1,
    )
    assert len(measurements) == 8
    assert set(row['operation'] for row in measurements) == {
        'ciphertext_aggregate',
        'randomness_aggregate',
        'aggregate_open',
        'online_aggregate_query',
    }
    assert correctness['matches_plaintext'] is True
    assert correctness['repetitions'] == 2
