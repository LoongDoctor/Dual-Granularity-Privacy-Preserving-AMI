"""AMI experiments with real traces and explicit scale modes.

The suite separates three quantities that are often conflated:
1. trace statistics and fixed-point correctness on the complete workload;
2. per-record ingestion latency measured on real trace values; and
3. online aggregation latency measured over valid Paillier ciphertext multisets.

For populations larger than the observed customer count, the existing
trace-driven virtual-meter mapping is emitted. Online scalability reuses a
small encrypted pool derived from real readings; this keeps every operand a
valid ciphertext while avoiding repeated measurement of the offline ingestion
path. The mode is explicitly labelled in every row.
"""

from __future__ import annotations

from dataclasses import dataclass
import gc
from time import perf_counter_ns

import numpy as np

try:
    import gmpy2
except ImportError:  # pragma: no cover
    gmpy2 = None
import pandas as pd

from rdhpre.paillier import (
    PaillierPublicKey,
    aggregate_ciphertexts,
    aggregate_randomness,
    encrypt,
    generate_keypair,
    open_with_randomness,
)

from .encoding import FixedPointCodec
from .workloads import build_virtual_aggregate


@dataclass(frozen=True)
class PublicationSuiteResult:
    trace_statistics: pd.DataFrame
    ingestion_latency: pd.DataFrame
    online_latency: pd.DataFrame
    correctness: pd.DataFrame
    population_map: pd.DataFrame


def _elapsed_ms(start_ns: int) -> float:
    return (perf_counter_ns() - start_ns) / 1_000_000


def _window_values(frame: pd.DataFrame, window: str) -> pd.Series:
    if window == "15min":
        return frame.iloc[0]
    if window == "1h":
        if len(frame) < 4:
            raise ValueError("at least four 15-minute rows are required for 1h")
        return frame.iloc[:4].sum(axis=0) * 0.25
    if window == "24h":
        if len(frame) < 96:
            # Small unit-test traces use all available slots and retain an
            # explicit duration label through the caller's selected windows.
            return frame.sum(axis=0) * 0.25
        return frame.iloc[:96].sum(axis=0) * 0.25
    raise ValueError(f"unsupported window: {window}")


def _aggregate_series(frame: pd.DataFrame, window: str) -> pd.Series:
    aggregate_kw = frame.sum(axis=1)
    if window == "15min":
        return aggregate_kw
    if window == "1h":
        return aggregate_kw.resample("1h").sum(min_count=1) * 0.25
    if window == "24h":
        return aggregate_kw.resample("24h").sum(min_count=1) * 0.25
    raise ValueError(f"unsupported window: {window}")


def run_publication_suite(
    observed: pd.DataFrame,
    *,
    populations: list[int],
    bit_sizes: list[int],
    repetitions: int = 30,
    warmups: int = 5,
    pool_size: int = 32,
    scale: int = 1000,
    seed: int = 2026,
    windows: list[str] | None = None,
    public_keys: dict[int, PaillierPublicKey] | None = None,
    repetition_batch_size: int = 10,
) -> PublicationSuiteResult:
    if observed.empty:
        raise ValueError("observed trace must not be empty")
    if repetitions <= 0 or warmups < 0:
        raise ValueError("invalid repetitions or warmups")
    if pool_size <= 0:
        raise ValueError("pool_size must be positive")
    if repetition_batch_size <= 0:
        raise ValueError("repetition_batch_size must be positive")
    selected_windows = windows or ["15min", "1h", "24h"]
    codec = FixedPointCodec(scale)

    trace_rows: list[dict[str, object]] = []
    mappings: list[pd.DataFrame] = []
    for population in populations:
        aggregate_15min, mapping = build_virtual_aggregate(
            observed, target_meters=population, seed=seed
        )
        mapping = mapping.assign(population=population)
        mappings.append(mapping)
        for window in selected_windows:
            if window == "15min":
                aggregate = aggregate_15min
            elif window == "1h":
                aggregate = aggregate_15min.resample("1h").sum(min_count=1) * 0.25
            elif window == "24h":
                aggregate = aggregate_15min.resample("24h").sum(min_count=1) * 0.25
            else:
                raise ValueError(f"unsupported window: {window}")
            trace_rows.append(
                {
                    "population": population,
                    "window": window,
                    "query_count": int(len(aggregate)),
                    "mean_value": float(aggregate.mean()),
                    "p50_value": float(aggregate.quantile(0.50)),
                    "p95_value": float(aggregate.quantile(0.95)),
                    "peak_value": float(aggregate.max()),
                    "unit": "kW" if window == "15min" else "kWh",
                    "observed_meter_count": min(population, observed.shape[1]),
                    "virtual_meter_count": max(0, population - observed.shape[1]),
                    "trace_mode": (
                        "observed" if population <= observed.shape[1]
                        else "deterministic-trace-expanded"
                    ),
                }
            )

    ingestion_rows: list[dict[str, object]] = []
    online_rows: list[dict[str, object]] = []
    correctness_rows: list[dict[str, object]] = []

    source_pool_size = min(pool_size, observed.shape[1])
    if source_pool_size == 0:
        raise ValueError("no observed clients available")

    for bits in bit_sizes:
        if public_keys is not None and bits in public_keys:
            public = public_keys[bits]
        else:
            public, _private = generate_keypair(bits)

        # Per-record ingestion uses real values from each operational window.
        for window in selected_windows:
            values = _window_values(observed.iloc[:, :source_pool_size], window)
            encoded = [codec.encode(float(value)) for value in values]
            for index in range(warmups + repetitions):
                message = encoded[index % len(encoded)]
                start = perf_counter_ns()
                encrypt(public, message)
                latency = _elapsed_ms(start)
                if index >= warmups:
                    ingestion_rows.append(
                        {
                            "paillier_bits": bits,
                            "window": window,
                            "repetition": index - warmups,
                            "operation": "protect_reading_paillier",
                            "latency_ms": latency,
                            "workload_mode": "observed-real-trace-value",
                        }
                    )

        # Build a valid encrypted pool once. Online aggregation deliberately
        # excludes offline ingestion and cycles this trace-derived pool.
        base_values = _window_values(
            observed.iloc[:, :source_pool_size], "15min"
        )
        encoded_pool = [codec.encode(float(value)) for value in base_values]
        protected_pool = [encrypt(public, value) for value in encoded_pool]
        ciphertext_pool = [row[0] for row in protected_pool]
        randomness_pool = [row[1] for row in protected_pool]

        for population in populations:
            ciphertexts = [
                ciphertext_pool[index % source_pool_size]
                for index in range(population)
            ]
            randomness_values = [
                randomness_pool[index % source_pool_size]
                for index in range(population)
            ]
            expected = sum(
                encoded_pool[index % source_pool_size]
                for index in range(population)
            )
            codec.assert_no_wraparound(expected, public.n)

            # Warm up the complete online path.
            for _ in range(warmups):
                aggregate_ciphertext = aggregate_ciphertexts(public, ciphertexts)
                aggregate_opening = aggregate_randomness(public, randomness_values)
                recovered = open_with_randomness(
                    public, aggregate_ciphertext, aggregate_opening
                )
                if recovered != expected:
                    raise AssertionError("warm-up aggregate mismatch")

            last_recovered = None
            for batch_start in range(0, repetitions, repetition_batch_size):
                batch_end = min(repetitions, batch_start + repetition_batch_size)
                for repetition in range(batch_start, batch_end):
                    query_start = perf_counter_ns()

                    start = perf_counter_ns()
                    aggregate_ciphertext = aggregate_ciphertexts(public, ciphertexts)
                    ciphertext_ms = _elapsed_ms(start)

                    start = perf_counter_ns()
                    aggregate_opening = aggregate_randomness(public, randomness_values)
                    randomness_ms = _elapsed_ms(start)

                    start = perf_counter_ns()
                    recovered = open_with_randomness(
                        public, aggregate_ciphertext, aggregate_opening
                    )
                    open_ms = _elapsed_ms(start)
                    query_ms = _elapsed_ms(query_start)
                    last_recovered = recovered

                    common = {
                        "population": population,
                        "paillier_bits": bits,
                        "repetition": repetition,
                        "workload_mode": "trace-derived-cyclic-valid-ciphertexts",
                        "encrypted_pool_size": source_pool_size,
                    }
                    for operation, latency in (
                        ("ciphertext_aggregate", ciphertext_ms),
                        ("randomness_aggregate", randomness_ms),
                        ("aggregate_open", open_ms),
                        ("online_aggregate_query", query_ms),
                    ):
                        online_rows.append(
                            {**common, "operation": operation, "latency_ms": latency}
                        )
                gc.collect()
                if gmpy2 is not None:
                    gmpy2.free_cache()

            correctness_rows.append(
                {
                    "population": population,
                    "paillier_bits": bits,
                    "encoded_plaintext_sum": expected,
                    "recovered_encoded_sum": last_recovered,
                    "matches_plaintext": last_recovered == expected,
                    "decoded_value": codec.decode_sum(int(last_recovered)),
                    "quantization_error_bound": codec.quantization_error_bound(
                        population
                    ),
                    "workload_mode": "trace-derived-cyclic-valid-ciphertexts",
                }
            )

    return PublicationSuiteResult(
        trace_statistics=pd.DataFrame(trace_rows),
        ingestion_latency=pd.DataFrame(ingestion_rows),
        online_latency=pd.DataFrame(online_rows),
        correctness=pd.DataFrame(correctness_rows),
        population_map=pd.concat(mappings, ignore_index=True),
    )
