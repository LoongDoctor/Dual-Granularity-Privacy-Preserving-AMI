"""Trace-driven Paillier ingestion and aggregate-query benchmark."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter_ns

import pandas as pd

from rdhpre.paillier import (
    aggregate_ciphertexts,
    aggregate_randomness,
    encrypt,
    generate_keypair,
    open_with_randomness,
)

from .encoding import FixedPointCodec
from .workloads import build_query_windows, build_virtual_population


@dataclass(frozen=True)
class TraceBenchmarkResult:
    measurements: pd.DataFrame
    correctness: pd.DataFrame
    population_map: pd.DataFrame


def _elapsed_ms(start_ns: int) -> float:
    return (perf_counter_ns() - start_ns) / 1_000_000


def run_paillier_trace_benchmark(
    observed: pd.DataFrame,
    *,
    populations: list[int],
    bit_sizes: list[int],
    repetitions: int = 30,
    scale: int = 1000,
    seed: int = 2026,
    windows: list[str] | None = None,
    dataset_mode: str = "trace-driven-observed",
) -> TraceBenchmarkResult:
    if repetitions <= 0:
        raise ValueError("repetitions must be positive")
    if not populations or not bit_sizes:
        raise ValueError("populations and bit_sizes must not be empty")
    codec = FixedPointCodec(scale)
    selected_windows = windows or ["15min"]
    allowed_windows = {"15min", "1h", "24h"}
    unknown = set(selected_windows) - allowed_windows
    if unknown:
        raise ValueError(f"unsupported windows: {sorted(unknown)}")
    measurement_rows: list[dict[str, object]] = []
    correctness_rows: list[dict[str, object]] = []
    mapping_frames: list[pd.DataFrame] = []

    for population in populations:
        expanded, mapping = build_virtual_population(
            observed, target_meters=population, seed=seed
        )
        mapping = mapping.assign(population=population)
        mapping_frames.append(mapping)
        window_frames = build_query_windows(expanded)
        for window in selected_windows:
            trace_values = window_frames[window].iloc[0].tolist()
            encoded_values = [codec.encode(value) for value in trace_values]
            plaintext_sum = sum(encoded_values)

            for bits in bit_sizes:
                public, _private = generate_keypair(bits)
                codec.assert_no_wraparound(plaintext_sum, public.n)
                for repetition in range(repetitions):
                    end_to_end_start = perf_counter_ns()

                    start = perf_counter_ns()
                    protected = [encrypt(public, value) for value in encoded_values]
                    batch_encrypt_ms = _elapsed_ms(start)
                    ciphertexts = [item[0] for item in protected]
                    randomness_values = [item[1] for item in protected]

                    start = perf_counter_ns()
                    aggregate_ciphertext = aggregate_ciphertexts(public, ciphertexts)
                    ciphertext_aggregate_ms = _elapsed_ms(start)

                    start = perf_counter_ns()
                    aggregate_opening = aggregate_randomness(public, randomness_values)
                    randomness_aggregate_ms = _elapsed_ms(start)

                    start = perf_counter_ns()
                    recovered = open_with_randomness(
                        public, aggregate_ciphertext, aggregate_opening
                    )
                    aggregate_open_ms = _elapsed_ms(start)
                    end_to_end_ms = _elapsed_ms(end_to_end_start)

                    common = {
                        "population": population,
                        "paillier_bits": bits,
                        "window": window,
                        "repetition": repetition,
                        "dataset_mode": dataset_mode,
                    }
                    for operation, latency in (
                        ("batch_encrypt", batch_encrypt_ms),
                        ("ciphertext_aggregate", ciphertext_aggregate_ms),
                        ("randomness_aggregate", randomness_aggregate_ms),
                        ("aggregate_open", aggregate_open_ms),
                        ("end_to_end_query", end_to_end_ms),
                    ):
                        measurement_rows.append(
                            {**common, "operation": operation, "latency_ms": latency}
                        )
                    correctness_rows.append(
                        {
                            "population": population,
                            "paillier_bits": bits,
                            "window": window,
                            "repetition": repetition,
                            "encoded_plaintext_sum": plaintext_sum,
                            "recovered_encoded_sum": recovered,
                            "matches_plaintext": recovered == plaintext_sum,
                            "decoded_value": codec.decode_sum(recovered),
                            "quantity_unit": "kW" if window == "15min" else "kWh",
                            "quantization_error_bound": codec.quantization_error_bound(
                                population
                            ),
                        }
                    )

    return TraceBenchmarkResult(
        measurements=pd.DataFrame(measurement_rows),
        correctness=pd.DataFrame(correctness_rows),
        population_map=pd.concat(mapping_frames, ignore_index=True),
    )
