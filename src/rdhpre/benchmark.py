"""Reproducible RD-HPRE and PRE baseline benchmark harness."""

from __future__ import annotations

import csv
import json
import os
import platform
import statistics as py_statistics
import sys
import time
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any, Callable, Iterable

from umbral import SecretKey, Signer, decrypt_reencrypted, encrypt as umbral_encrypt
from umbral import generate_kfrags as umbral_generate_kfrags
from umbral import reencrypt as umbral_reencrypt

from .afgh import (
    decapsulate_reencrypted as afgh_decap,
    encapsulate as afgh_encap,
    generate_keypair as afgh_keygen,
    generate_rekey as afgh_rekey,
    reencrypt as afgh_reencrypt,
)
from .conditioned_umbral import recover_condition_secret_from_collusion
from .paillier import aggregate_ciphertexts, aggregate_randomness, generate_keypair
from .scheme import DelegateeClient, Owner, ProxyService
from .statistics import summarize_samples


@dataclass(frozen=True)
class BenchmarkConfig:
    paillier_bits: tuple[int, ...] = (2048, 3072)
    repetitions: int = 30
    warmup: int = 5
    keygen_repetitions: int = 5
    aggregate_sizes: tuple[int, ...] = (2, 4, 8, 16, 32, 64, 128, 256)
    threshold_configs: tuple[tuple[int, int], ...] = ((1, 1), (2, 3), (3, 5))
    bootstrap_rounds: int = 2000
    seed: int = 20260714
    include_baselines: bool = True
    include_rdhpre: bool = True


@dataclass(frozen=True)
class BenchmarkOutputs:
    raw_csv: Path
    summary_csv: Path
    sizes_csv: Path
    environment_json: Path


def _cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def _environment(config: BenchmarkConfig) -> dict[str, Any]:
    packages = {}
    for name in ("umbral", "cryptography", "PyNaCl", "py-ecc", "pytest", "numpy", "pandas", "matplotlib"):
        try:
            packages[name] = version(name)
        except Exception:
            packages[name] = "not-installed"
    return {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "python": sys.version,
        "platform": platform.platform(),
        "cpu_model": _cpu_model(),
        "logical_cpus": os.cpu_count(),
        "packages": packages,
        "config": asdict(config),
        "notes": [
            "Wall-clock times use time.perf_counter_ns().",
            "All cryptographic operations are single-threaded at the Python API level.",
            "Umbral 0.3.0 is an archived reference implementation and is not claimed as a production library.",
            "AFGH is a CPA-level pairing baseline, not a CCA-secure instantiation.",
        ],
    }


def _time_call(function: Callable[[], Any]) -> tuple[int, Any]:
    start = time.perf_counter_ns()
    result = function()
    return time.perf_counter_ns() - start, result


def _measure(
    rows: list[dict[str, Any]],
    *,
    scheme: str,
    operation: str,
    function: Callable[[], Any],
    repetitions: int,
    warmup: int,
    paillier_bits: int = 0,
    threshold: int = 0,
    shares: int = 0,
    aggregate_size: int = 0,
) -> Any:
    result: Any = None
    for _ in range(warmup):
        result = function()
    for repetition in range(repetitions):
        duration_ns, result = _time_call(function)
        rows.append(
            {
                "scheme": scheme,
                "operation": operation,
                "paillier_bits": paillier_bits,
                "threshold": threshold,
                "shares": shares,
                "aggregate_size": aggregate_size,
                "repetition": repetition,
                "duration_ns": duration_ns,
                "duration_ms": duration_ns / 1_000_000,
            }
        )
    return result


def _benchmark_afgh(rows: list[dict[str, Any]], config: BenchmarkConfig, sizes: list[dict[str, Any]]) -> None:
    alice_public, alice_secret = afgh_keygen()
    bob_public, bob_secret = afgh_keygen()
    capsule, expected_key = afgh_encap(alice_public)
    rekey = afgh_rekey(alice_secret, bob_public)
    transformed = afgh_reencrypt(rekey, capsule)
    assert afgh_decap(bob_secret, transformed) == expected_key

    _measure(rows, scheme="AFGH-CPA", operation="afgh_keygen", function=afgh_keygen,
             repetitions=config.repetitions, warmup=config.warmup)
    _measure(rows, scheme="AFGH-CPA", operation="afgh_encapsulate",
             function=lambda: afgh_encap(alice_public), repetitions=config.repetitions,
             warmup=config.warmup)
    _measure(rows, scheme="AFGH-CPA", operation="afgh_rekey",
             function=lambda: afgh_rekey(alice_secret, bob_public),
             repetitions=config.repetitions, warmup=config.warmup)
    _measure(rows, scheme="AFGH-CPA", operation="afgh_reencrypt",
             function=lambda: afgh_reencrypt(rekey, capsule),
             repetitions=config.repetitions, warmup=config.warmup)
    _measure(rows, scheme="AFGH-CPA", operation="afgh_decap",
             function=lambda: afgh_decap(bob_secret, transformed),
             repetitions=config.repetitions, warmup=config.warmup)

    sizes.extend(
        [
            {"scheme": "AFGH-CPA", "artifact": "capsule", "bytes": capsule.serialized_size()},
            {"scheme": "AFGH-CPA", "artifact": "rekey", "bytes": rekey.serialized_size()},
            {"scheme": "AFGH-CPA", "artifact": "transformed_capsule", "bytes": transformed.serialized_size()},
        ]
    )


def _benchmark_standard_umbral(rows: list[dict[str, Any]], config: BenchmarkConfig, sizes: list[dict[str, Any]]) -> None:
    alice_secret = SecretKey.random()
    alice_public = alice_secret.public_key()
    signing_secret = SecretKey.random()
    signer = Signer(signing_secret)
    verifying_public = signing_secret.public_key()
    bob_secret = SecretKey.random()
    bob_public = bob_secret.public_key()
    payload = b"U" * 256
    capsule, ciphertext = umbral_encrypt(alice_public, payload)
    kfrags = umbral_generate_kfrags(alice_secret, bob_public, signer, threshold=1, shares=1)
    cfrag = umbral_reencrypt(capsule, kfrags[0])
    verified_cfrag = cfrag.cfrag.verify(capsule, verifying_public, alice_public, bob_public)
    assert decrypt_reencrypted(bob_secret, alice_public, capsule, [verified_cfrag], ciphertext) == payload

    _measure(rows, scheme="Umbral-standard", operation="umbral_keygen",
             function=SecretKey.random, repetitions=config.repetitions, warmup=config.warmup)
    _measure(rows, scheme="Umbral-standard", operation="umbral_encrypt_256B",
             function=lambda: umbral_encrypt(alice_public, payload),
             repetitions=config.repetitions, warmup=config.warmup)
    _measure(rows, scheme="Umbral-standard", operation="umbral_rekey_1of1",
             function=lambda: umbral_generate_kfrags(alice_secret, bob_public, signer, 1, 1),
             repetitions=config.repetitions, warmup=config.warmup, threshold=1, shares=1)
    _measure(rows, scheme="Umbral-standard", operation="umbral_reencrypt_1of1",
             function=lambda: umbral_reencrypt(capsule, kfrags[0]),
             repetitions=config.repetitions, warmup=config.warmup, threshold=1, shares=1)
    _measure(rows, scheme="Umbral-standard", operation="umbral_decrypt_1of1",
             function=lambda: decrypt_reencrypted(bob_secret, alice_public, capsule, [verified_cfrag], ciphertext),
             repetitions=config.repetitions, warmup=config.warmup, threshold=1, shares=1)

    recovered = recover_condition_secret_from_collusion(kfrags, bob_secret)
    assert recovered.to_secret_bytes() == alice_secret.to_secret_bytes()

    sizes.extend(
        [
            {"scheme": "Umbral-standard", "artifact": "capsule", "bytes": len(bytes(capsule))},
            {"scheme": "Umbral-standard", "artifact": "ciphertext_256B", "bytes": len(ciphertext)},
            {"scheme": "Umbral-standard", "artifact": "kfrag_1of1", "bytes": len(bytes(kfrags[0]))},
            {"scheme": "Umbral-standard", "artifact": "cfrag", "bytes": len(bytes(verified_cfrag))},
        ]
    )


def _benchmark_rdhpre_for_bits(
    rows: list[dict[str, Any]], config: BenchmarkConfig, sizes: list[dict[str, Any]], bits: int
) -> None:
    _measure(rows, scheme="Paillier", operation="paillier_keygen",
             function=lambda: generate_keypair(bits), repetitions=config.keygen_repetitions,
             warmup=0, paillier_bits=bits)

    owner = Owner.create("alice", paillier_bits=bits)
    bob = DelegateeClient.create("bob")
    proxy = ProxyService()
    record_counter = 0

    def encrypt_record():
        nonlocal record_counter
        record_counter += 1
        return owner.encrypt_item(123456789, label=f"bench-{record_counter}", epoch=1)

    record = _measure(rows, scheme="RD-HPRE", operation="rdhpre_encrypt_record",
                      function=encrypt_record, repetitions=config.repetitions,
                      warmup=config.warmup, paillier_bits=bits)

    for threshold, shares in config.threshold_configs:
        delegation = _measure(
            rows, scheme="RD-HPRE", operation="rdhpre_rekey",
            function=lambda t=threshold, s=shares: owner.delegate(record.public.context, bob, threshold=t, shares=s),
            repetitions=config.repetitions, warmup=config.warmup,
            paillier_bits=bits, threshold=threshold, shares=shares,
        )
        cfrags = _measure(
            rows, scheme="RD-HPRE", operation="rdhpre_reencrypt",
            function=lambda d=delegation, t=threshold: proxy.transform(record.public.token, d, active_epoch=1, count=t),
            repetitions=config.repetitions, warmup=config.warmup,
            paillier_bits=bits, threshold=threshold, shares=shares,
        )
        opened = _measure(
            rows, scheme="RD-HPRE", operation="rdhpre_decap_open",
            function=lambda frags=cfrags: bob.open_item(record.public, frags),
            repetitions=config.repetitions, warmup=config.warmup,
            paillier_bits=bits, threshold=threshold, shares=shares,
        )
        assert opened == 123456789

        sizes.extend(
            [
                {"scheme": f"RD-HPRE-{bits}", "artifact": f"kfrags_{threshold}of{shares}", "bytes": sum(len(bytes(k)) for k in delegation.kfrags)},
                {"scheme": f"RD-HPRE-{bits}", "artifact": f"cfrags_{threshold}of{shares}", "bytes": sum(len(bytes(c)) for c in cfrags)},
            ]
        )

    token_sizes = record.public.token.serialized_sizes()
    sizes.append({"scheme": f"RD-HPRE-{bits}", "artifact": "paillier_ciphertext", "bytes": owner.paillier_public.ciphertext_bytes})
    for artifact, byte_count in token_sizes.items():
        sizes.append({"scheme": f"RD-HPRE-{bits}", "artifact": artifact, "bytes": byte_count})

    max_size = max(config.aggregate_sizes)
    aggregate_records = [
        owner.encrypt_item(index + 1, label=f"agg-{index}", epoch=2)
        for index in range(max_size)
    ]
    for aggregate_size in config.aggregate_sizes:
        subset = aggregate_records[:aggregate_size]
        _measure(
            rows, scheme="Paillier", operation=f"aggregate_eval_{aggregate_size}",
            function=lambda ss=subset: (
                aggregate_ciphertexts(owner.paillier_public, [record.public.ciphertext for record in ss]),
                aggregate_randomness(owner.paillier_public, [record.randomness for record in ss]),
            ),
            repetitions=config.repetitions, warmup=config.warmup,
            paillier_bits=bits, aggregate_size=aggregate_size,
        )
        aggregate = _measure(
            rows, scheme="RD-HPRE", operation=f"aggregate_token_gen_{aggregate_size}",
            function=lambda ss=subset: owner.create_aggregate_only(ss, epoch=2),
            repetitions=config.repetitions, warmup=config.warmup,
            paillier_bits=bits, aggregate_size=aggregate_size,
        )
        delegation = owner.delegate(aggregate.public.context, bob, threshold=1, shares=1)
        cfrags = proxy.transform(aggregate.public.token, delegation, active_epoch=2, count=1)
        result = _measure(
            rows, scheme="RD-HPRE", operation=f"aggregate_open_{aggregate_size}",
            function=lambda a=aggregate, fs=cfrags: bob.open_aggregate(a.public, fs),
            repetitions=config.repetitions, warmup=config.warmup,
            paillier_bits=bits, aggregate_size=aggregate_size,
        )
        assert result == aggregate_size * (aggregate_size + 1) // 2


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _summaries(rows: list[dict[str, Any]], config: BenchmarkConfig) -> list[dict[str, Any]]:
    groups: dict[tuple[Any, ...], list[float]] = {}
    dimensions = ("scheme", "operation", "paillier_bits", "threshold", "shares", "aggregate_size")
    for row in rows:
        key = tuple(row[field] for field in dimensions)
        groups.setdefault(key, []).append(float(row["duration_ms"]))

    summary_rows = []
    for key, values in sorted(groups.items(), key=lambda item: tuple(str(v) for v in item[0])):
        stats = summarize_samples(
            values,
            bootstrap_rounds=config.bootstrap_rounds,
            seed=config.seed,
        )
        row = dict(zip(dimensions, key))
        row.update(stats)
        summary_rows.append(row)
    return summary_rows


def run_benchmarks(config: BenchmarkConfig, output_dir: Path) -> BenchmarkOutputs:
    if config.repetitions <= 0 or config.warmup < 0 or config.keygen_repetitions <= 0:
        raise ValueError("invalid benchmark repetition configuration")
    output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    sizes: list[dict[str, Any]] = []

    if config.include_baselines:
        _benchmark_afgh(rows, config, sizes)
        _benchmark_standard_umbral(rows, config, sizes)
    if config.include_rdhpre:
        for bits in config.paillier_bits:
            _benchmark_rdhpre_for_bits(rows, config, sizes, bits)
    if not rows:
        raise ValueError("benchmark configuration selected no suites")

    raw_path = output_dir / "raw_timings.csv"
    summary_path = output_dir / "summary_timings.csv"
    sizes_path = output_dir / "artifact_sizes.csv"
    environment_path = output_dir / "environment.json"

    raw_fields = [
        "scheme", "operation", "paillier_bits", "threshold", "shares",
        "aggregate_size", "repetition", "duration_ns", "duration_ms",
    ]
    _write_csv(raw_path, rows, raw_fields)
    summary_rows = _summaries(rows, config)
    summary_fields = [
        "scheme", "operation", "paillier_bits", "threshold", "shares",
        "aggregate_size", "count", "mean", "median", "stdev", "min", "max",
        "p05", "p95", "ci95_low", "ci95_high",
        "ci95_mean_low", "ci95_mean_high",
        "ci95_median_low", "ci95_median_high",
    ]
    _write_csv(summary_path, summary_rows, summary_fields)
    _write_csv(sizes_path, sizes, ["scheme", "artifact", "bytes"])
    environment_path.write_text(json.dumps(_environment(config), indent=2), encoding="utf-8")

    return BenchmarkOutputs(raw_path, summary_path, sizes_path, environment_path)
