"""Metadata-plane lifecycle benchmarks for AMI membership and revocation."""

from __future__ import annotations

from hashlib import sha256
from time import perf_counter_ns

import pandas as pd

from .contexts import AMIAggregateScope


def _elapsed_ms(start: int) -> float:
    return (perf_counter_ns() - start) / 1_000_000


def _scope(meters: tuple[str, ...]) -> AMIAggregateScope:
    return AMIAggregateScope(
        region="R1",
        feeder="F1",
        meters=meters,
        window_start="2014-01-01T00:00:00Z",
        window_end="2014-01-01T01:00:00Z",
        purpose="dr-verification",
    )


def benchmark_lifecycle_operations(
    populations: list[int], *, repetitions: int = 30
) -> pd.DataFrame:
    if repetitions <= 0:
        raise ValueError("repetitions must be positive")
    rows: list[dict[str, object]] = []
    for population in populations:
        if population < 2:
            raise ValueError("lifecycle populations must be at least two")
        meters = tuple(f"M{index + 1:05d}" for index in range(population))
        for repetition in range(repetitions):
            start = perf_counter_ns()
            joined = meters + (f"M{population + 1:05d}",)
            _scope(joined).member_digest()
            join_ms = _elapsed_ms(start)

            start = perf_counter_ns()
            offline = meters[:-1]
            _scope(offline).member_digest()
            offline_ms = _elapsed_ms(start)

            start = perf_counter_ns()
            canonical_digest = _scope(tuple(reversed(meters))).member_digest()
            update_ms = _elapsed_ms(start)

            start = perf_counter_ns()
            epoch = 8
            sha256(
                b"AMI-EPOCH-v1"
                + bytes.fromhex(canonical_digest)
                + epoch.to_bytes(8, "big")
            ).digest()
            revoke_ms = _elapsed_ms(start)

            for operation, latency in (
                ("meter_join", join_ms),
                ("meter_offline", offline_ms),
                ("canonical_set_update", update_ms),
                ("epoch_revocation", revoke_ms),
            ):
                rows.append(
                    {
                        "population": population,
                        "repetition": repetition,
                        "operation": operation,
                        "latency_ms": latency,
                    }
                )
    return pd.DataFrame(rows)
