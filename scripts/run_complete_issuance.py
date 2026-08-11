#!/usr/bin/env python3
"""Benchmark complete aggregate-capability issuance paths.

The ad-hoc path validates a canonical component set, retrieves utility-side
openings, constructs an aggregate token, generates a delegation, performs proxy
transformation, recovers the aggregate opening, and opens the Paillier sum.

The periodic path assumes the ciphertext product, opening product, canonical
member digest, and availability version were accumulated and frozen during
AMI ingestion. Release therefore times token construction, delegation, proxy
transformation, recipient recovery, and Paillier opening.

This script is portable and uses the same prototype modules as the manuscript.
Full 2048/3072-bit, 10,000-meter runs can take a long time. Use --quick first.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
import json
import math
import sys

import numpy as np
import pandas as pd

from rdhpre.context import AuthorizationContext
from rdhpre.paillier import (
    PaillierPublicKey,
    aggregate_ciphertexts,
    aggregate_randomness,
    encrypt,
    open_with_randomness,
)
from rdhpre.scheme import (
    AggregateMember,
    DelegateeClient,
    Owner,
    ProxyService,
    PublicAggregate,
    _ciphertext_digest,
    _encode_randomness,
    _member_set_digest,
)


@dataclass(frozen=True)
class VaultRecord:
    label: str
    ciphertext: int
    randomness: int
    epoch: int


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--populations", type=int, nargs="+", default=[50, 100, 500, 1000, 5000, 10000])
    p.add_argument("--bits", type=int, nargs="+", default=[2048, 3072])
    p.add_argument("--repetitions", type=int, default=30)
    p.add_argument("--warmups", type=int, default=5)
    p.add_argument("--threshold", type=int, default=1)
    p.add_argument("--shares", type=int, default=1)
    p.add_argument("--epoch", type=int, default=1)
    p.add_argument("--seed", type=int, default=20260722)
    p.add_argument("--quick", action="store_true", help="Use 1024-bit, 10/50 meters, 2 repetitions.")
    return p.parse_args()


def elapsed_ms(start_ns: int) -> float:
    return (perf_counter_ns() - start_ns) / 1_000_000.0


def build_vault(owner: Owner, population: int, rng: np.random.Generator, epoch: int) -> list[VaultRecord]:
    records: list[VaultRecord] = []
    for index in range(population):
        # Positive fixed-point-like load values; values only affect correctness,
        # while timing is dominated by cryptographic operations.
        message = int(rng.integers(1_000, 100_000))
        ciphertext, randomness = encrypt(owner.paillier_public, message)
        records.append(
            VaultRecord(
                label=f"meter:M{index + 1:05d}/window:W0001",
                ciphertext=ciphertext,
                randomness=randomness,
                epoch=epoch,
            )
        )
    return records


def precompute_snapshot(owner: Owner, records: list[VaultRecord], epoch: int):
    public = owner.paillier_public
    members = tuple(
        AggregateMember(n=public.n, label=r.label, ciphertext=r.ciphertext)
        for r in records
    )
    aggregate_ciphertext = aggregate_ciphertexts(public, [r.ciphertext for r in records])
    aggregate_opening = aggregate_randomness(public, [r.randomness for r in records])
    set_digest = _member_set_digest(members)
    expected = sum(
        open_with_randomness(public, r.ciphertext, r.randomness) for r in records
    )
    return members, aggregate_ciphertext, aggregate_opening, set_digest, expected


def issue_from_snapshot(
    owner: Owner,
    delegatee: DelegateeClient,
    proxy: ProxyService,
    *,
    members: tuple[AggregateMember, ...],
    aggregate_ciphertext: int,
    aggregate_opening: int,
    set_digest: bytes,
    epoch: int,
    threshold: int,
    shares: int,
) -> tuple[int, int]:
    public = owner.paillier_public
    context = AuthorizationContext(
        owner_id=owner.owner_id,
        paillier_n=public.n,
        label=f"aggregate:{set_digest.hex()}",
        epoch=epoch,
        mode="aggregate",
        ciphertext_digest=_ciphertext_digest(public.n, aggregate_ciphertext),
        set_digest=set_digest,
    )
    token = owner.authority.encapsulate(context, _encode_randomness(public, aggregate_opening))
    aggregate = PublicAggregate(
        owner_id=owner.owner_id,
        n=public.n,
        aggregate_ciphertext=aggregate_ciphertext,
        members=members,
        epoch=epoch,
        context=context,
        token=token,
    )
    delegation = owner.delegate(context, delegatee, threshold=threshold, shares=shares)
    cfrags = proxy.transform(token, delegation, active_epoch=epoch)
    recovered = delegatee.open_aggregate(aggregate, cfrags)
    token_bytes = sum(token.serialized_sizes().values())
    return recovered, token_bytes


def summarize(raw: pd.DataFrame) -> pd.DataFrame:
    grouped = raw.groupby(["strategy", "population", "paillier_bits"], dropna=False)
    rows = []
    for keys, group in grouped:
        values = group["total_ms"]
        p50 = float(values.quantile(0.50))
        rows.append(
            {
                "strategy": keys[0],
                "population": int(keys[1]),
                "paillier_bits": int(keys[2]),
                "repetitions": int(len(group)),
                "mean_ms": float(values.mean()),
                "std_ms": float(values.std()),
                "p50_ms": p50,
                "p95_ms": float(values.quantile(0.95)),
                "p99_ms": float(values.quantile(0.99)),
                "releases_per_second_p50": 1000.0 / p50,
                "meter_equivalent_per_second_p50": 1000.0 * int(keys[1]) / p50,
                "token_bytes": int(group["token_bytes"].iloc[0]),
                "all_correct": bool(group["correct"].all()),
            }
        )
    return pd.DataFrame(rows).sort_values(["strategy", "paillier_bits", "population"])


def main() -> int:
    args = parse_args()
    if args.quick:
        args.bits = [1024]
        args.populations = [10, 50]
        args.repetitions = 2
        args.warmups = 1
    if args.threshold <= 0 or args.shares < args.threshold:
        raise SystemExit("require 1 <= threshold <= shares")
    if args.repetitions <= 0 or args.warmups < 0:
        raise SystemExit("invalid repetition counts")

    args.output.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(args.seed)
    rows: list[dict[str, object]] = []

    for bits in args.bits:
        owner = Owner.create("utility", paillier_bits=bits)
        delegatee = DelegateeClient.create("authorized-recipient")
        proxy = ProxyService()
        max_population = max(args.populations)
        vault = build_vault(owner, max_population, rng, args.epoch)

        for population in args.populations:
            selected = vault[:population]
            snapshot = precompute_snapshot(owner, selected, args.epoch)
            expected = snapshot[-1]

            for strategy in ("ad-hoc", "periodic-accumulator"):
                for repetition in range(args.warmups + args.repetitions):
                    start = perf_counter_ns()
                    if strategy == "ad-hoc":
                        # Validate canonical component metadata and retrieve
                        # utility-side openings before constructing the snapshot.
                        if any(r.epoch != args.epoch or not r.label for r in selected):
                            raise RuntimeError("invalid component metadata")
                        current_snapshot = precompute_snapshot(owner, selected, args.epoch)
                        component_reads = population
                    else:
                        current_snapshot = snapshot
                        component_reads = 0

                    recovered, token_bytes = issue_from_snapshot(
                        owner,
                        delegatee,
                        proxy,
                        members=current_snapshot[0],
                        aggregate_ciphertext=current_snapshot[1],
                        aggregate_opening=current_snapshot[2],
                        set_digest=current_snapshot[3],
                        epoch=args.epoch,
                        threshold=args.threshold,
                        shares=args.shares,
                    )
                    total_ms = elapsed_ms(start)
                    if repetition >= args.warmups:
                        rows.append(
                            {
                                "strategy": strategy,
                                "population": population,
                                "paillier_bits": bits,
                                "repetition": repetition - args.warmups,
                                "total_ms": total_ms,
                                "token_bytes": token_bytes,
                                "release_component_reads": component_reads,
                                "recovered_plaintext": recovered,
                                "expected_plaintext": expected,
                                "correct": recovered == expected,
                            }
                        )

    raw = pd.DataFrame(rows)
    summary = summarize(raw)
    raw.to_csv(args.output / "complete_issuance_raw.csv", index=False)
    summary.to_csv(args.output / "complete_issuance_summary.csv", index=False)
    manifest = {
        "populations": args.populations,
        "paillier_bits": args.bits,
        "repetitions": args.repetitions,
        "warmups": args.warmups,
        "threshold": args.threshold,
        "shares": args.shares,
        "seed": args.seed,
        "all_correct": bool(raw["correct"].all()),
        "interpretation": {
            "ad-hoc": "component validation/retrieval, products, token, PRE transform, recovery, Paillier opening",
            "periodic-accumulator": "frozen products/digests, token, PRE transform, recovery, Paillier opening",
        },
    }
    (args.output / "complete_issuance_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(summary.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
