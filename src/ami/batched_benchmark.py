"""Short-lived benchmark batches for the AMI evaluation."""

from __future__ import annotations

from time import perf_counter_ns
from hashlib import shake_256
from math import gcd

from rdhpre.paillier import (
    PaillierPublicKey,
    aggregate_ciphertexts,
    aggregate_randomness,
    encrypt,
    open_with_randomness,
)



def deterministic_randomness(public_key: PaillierPublicKey, label: str) -> int:
    """Derive reproducible full-width benchmark randomness in Z_n^*.

    This is used only by the measurement harness. Production encryption still
    uses a CSPRNG. Randomness derivation occurs outside timed regions.
    """
    counter = 0
    output_length = public_key.modulus_bytes + 16
    while True:
        material = f"AMI-BENCH-RHO-v1|{label}|{counter}".encode()
        candidate = int.from_bytes(shake_256(material).digest(output_length), "big")
        rho = candidate % (public_key.n - 1) + 1
        if gcd(rho, public_key.n) == 1:
            return rho
        counter += 1


def _elapsed_ms(start_ns: int) -> float:
    return (perf_counter_ns() - start_ns) / 1_000_000


def run_ingestion_batch(
    public_key: PaillierPublicKey,
    *,
    values: list[int],
    bit_size: int,
    window: str,
    batch_index: int,
    repetitions: int = 10,
    warmups: int = 5,
) -> list[dict[str, object]]:
    if not values:
        raise ValueError("values must not be empty")
    if repetitions <= 0 or warmups < 0 or batch_index < 0:
        raise ValueError("invalid batch parameters")
    for index in range(warmups):
        rho = deterministic_randomness(
            public_key, f"ingest|{bit_size}|{window}|{batch_index}|warm|{index}"
        )
        encrypt(public_key, values[index % len(values)], randomness=rho)
    rows: list[dict[str, object]] = []
    offset = batch_index * repetitions
    for local_index in range(repetitions):
        message = values[(offset + local_index) % len(values)]
        rho = deterministic_randomness(
            public_key, f"ingest|{bit_size}|{window}|{batch_index}|measure|{local_index}"
        )
        start = perf_counter_ns()
        encrypt(public_key, message, randomness=rho)
        rows.append(
            {
                "paillier_bits": bit_size,
                "window": window,
                "batch_index": batch_index,
                "repetition": offset + local_index,
                "operation": "protect_reading_paillier",
                "latency_ms": _elapsed_ms(start),
                "workload_mode": "observed-real-trace-value",
            }
        )
    return rows


def run_online_batch(
    public_key: PaillierPublicKey,
    *,
    encoded_pool: list[int],
    population: int,
    bit_size: int,
    batch_index: int,
    repetitions: int = 10,
    warmups: int = 5,
) -> tuple[list[dict[str, object]], dict[str, object]]:
    if not encoded_pool:
        raise ValueError("encoded_pool must not be empty")
    if population <= 0 or repetitions <= 0 or warmups < 0 or batch_index < 0:
        raise ValueError("invalid online batch parameters")

    protected_pool = [
        encrypt(
            public_key,
            value,
            randomness=deterministic_randomness(
                public_key, f"online|{bit_size}|{population}|{batch_index}|pool|{index}"
            ),
        )
        for index, value in enumerate(encoded_pool)
    ]
    ciphertext_pool = [row[0] for row in protected_pool]
    randomness_pool = [row[1] for row in protected_pool]
    pool_size = len(encoded_pool)
    ciphertexts = [ciphertext_pool[index % pool_size] for index in range(population)]
    randomness_values = [randomness_pool[index % pool_size] for index in range(population)]
    expected = sum(encoded_pool[index % pool_size] for index in range(population))

    for _ in range(warmups):
        aggregate_ciphertext = aggregate_ciphertexts(public_key, ciphertexts)
        aggregate_opening = aggregate_randomness(public_key, randomness_values)
        recovered = open_with_randomness(public_key, aggregate_ciphertext, aggregate_opening)
        if recovered != expected:
            raise AssertionError("warm-up aggregate mismatch")

    rows: list[dict[str, object]] = []
    offset = batch_index * repetitions
    last_recovered: int | None = None
    for local_index in range(repetitions):
        query_start = perf_counter_ns()

        start = perf_counter_ns()
        aggregate_ciphertext = aggregate_ciphertexts(public_key, ciphertexts)
        ciphertext_ms = _elapsed_ms(start)

        start = perf_counter_ns()
        aggregate_opening = aggregate_randomness(public_key, randomness_values)
        randomness_ms = _elapsed_ms(start)

        start = perf_counter_ns()
        recovered = open_with_randomness(public_key, aggregate_ciphertext, aggregate_opening)
        open_ms = _elapsed_ms(start)
        query_ms = _elapsed_ms(query_start)
        last_recovered = recovered

        common = {
            "population": population,
            "paillier_bits": bit_size,
            "batch_index": batch_index,
            "repetition": offset + local_index,
            "workload_mode": "trace-derived-cyclic-valid-ciphertexts",
            "encrypted_pool_size": pool_size,
        }
        for operation, latency in (
            ("ciphertext_aggregate", ciphertext_ms),
            ("randomness_aggregate", randomness_ms),
            ("aggregate_open", open_ms),
            ("online_aggregate_query", query_ms),
        ):
            rows.append({**common, "operation": operation, "latency_ms": latency})

    correctness = {
        "population": population,
        "paillier_bits": bit_size,
        "batch_index": batch_index,
        "repetitions": repetitions,
        "encoded_plaintext_sum": expected,
        "recovered_encoded_sum": last_recovered,
        "matches_plaintext": last_recovered == expected,
        "workload_mode": "trace-derived-cyclic-valid-ciphertexts",
    }
    return rows, correctness
