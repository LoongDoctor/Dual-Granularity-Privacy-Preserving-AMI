from __future__ import annotations

import pandas as pd

from ami.publication_suite import run_publication_suite


def _tiny_trace() -> pd.DataFrame:
    index = pd.date_range('2014-01-01', periods=8, freq='15min')
    return pd.DataFrame(
        {
            'MT_001': [1.0, 1.2, 1.1, 1.3, 1.4, 1.2, 1.1, 1.0],
            'MT_002': [2.0, 2.2, 2.1, 2.3, 2.4, 2.2, 2.1, 2.0],
            'MT_003': [3.0, 3.2, 3.1, 3.3, 3.4, 3.2, 3.1, 3.0],
            'MT_004': [4.0, 4.2, 4.1, 4.3, 4.4, 4.2, 4.1, 4.0],
        },
        index=index,
    )


def test_publication_suite_reports_real_trace_correctness_and_online_scaling():
    result = run_publication_suite(
        _tiny_trace(),
        populations=[4, 8],
        bit_sizes=[1024],
        repetitions=2,
        warmups=1,
        pool_size=4,
        windows=['15min', '1h'],
        seed=2026,
    )

    assert not result.trace_statistics.empty
    assert set(result.trace_statistics['window']) == {'15min', '1h'}
    assert set(result.online_latency['population']) == {4, 8}
    assert set(result.online_latency['operation']) == {
        'ciphertext_aggregate',
        'randomness_aggregate',
        'aggregate_open',
        'online_aggregate_query',
    }
    assert result.correctness['matches_plaintext'].all()
    assert set(result.ingestion_latency['paillier_bits']) == {1024}
    assert result.population_map['population'].max() == 8


def test_publication_suite_accepts_fixed_public_keys(monkeypatch):
    from rdhpre.paillier import generate_keypair
    import ami.publication_suite as module

    public, _ = generate_keypair(1024)

    def fail_keygen(bits):
        raise AssertionError('key generation must not run when a fixed key is supplied')

    monkeypatch.setattr(module, 'generate_keypair', fail_keygen)
    result = module.run_publication_suite(
        _tiny_trace(),
        populations=[4],
        bit_sizes=[1024],
        repetitions=1,
        warmups=0,
        pool_size=2,
        windows=['15min'],
        public_keys={1024: public},
    )
    assert result.correctness['matches_plaintext'].all()


def test_publication_suite_batches_repetitions_without_losing_samples():
    result = run_publication_suite(
        _tiny_trace(),
        populations=[4],
        bit_sizes=[1024],
        repetitions=5,
        warmups=0,
        pool_size=2,
        windows=['15min'],
        repetition_batch_size=2,
    )
    query = result.online_latency[
        result.online_latency['operation'] == 'online_aggregate_query'
    ]
    assert sorted(query['repetition'].tolist()) == [0, 1, 2, 3, 4]
