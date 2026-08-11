#!/usr/bin/env python3
"""Run the AMI evaluation in independent short-lived benchmark batches."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys

import pandas as pd

from ami.dataset import DatasetSpec, load_electricity_load_diagrams
from ami.encoding import FixedPointCodec
from ami.lifecycle import benchmark_lifecycle_operations
from ami.mode_comparison import build_mode_comparison
from ami.publication_plotting import generate_publication_figures
from ami.security_regression import run_ami_attack_regressions
from ami.trace_analysis import analyze_trace
from ami.workloads import build_virtual_aggregate


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--start", default="2014-01-01")
    parser.add_argument("--end", default="2014-01-31")
    parser.add_argument(
        "--populations", type=int, nargs="+", default=[50, 100, 500, 1000, 5000, 10000]
    )
    parser.add_argument("--bits", type=int, nargs="+", default=[2048, 3072])
    parser.add_argument("--batches", type=int, default=3)
    parser.add_argument("--repetitions-per-batch", type=int, default=10)
    parser.add_argument("--warmups", type=int, default=5)
    parser.add_argument("--pool-size", type=int, default=16)
    parser.add_argument("--scale", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument(
        "--keys",
        type=Path,
        default=Path(__file__).resolve().parent / "benchmark_public_keys.json",
    )
    parser.add_argument(
        "--artifact-sizes",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "results" / "reference_run" / "lower_layer" / "artifact_sizes.csv",
        help="Serialized lower-layer artifact sizes used for release-communication comparisons.",
    )
    return parser.parse_args()


def file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def latency_summary(frame: pd.DataFrame) -> pd.DataFrame:
    grouping = [
        column
        for column in frame.columns
        if column not in {"latency_ms", "repetition", "batch_index"}
    ]
    return (
        frame.groupby(grouping, dropna=False)["latency_ms"]
        .agg(
            repetitions="count",
            mean_ms="mean",
            std_ms="std",
            p50_ms=lambda s: s.quantile(0.50),
            p95_ms=lambda s: s.quantile(0.95),
            p99_ms=lambda s: s.quantile(0.99),
            min_ms="min",
            max_ms="max",
        )
        .reset_index()
    )


def window_values(frame: pd.DataFrame, window: str, pool_size: int) -> pd.Series:
    selected = frame.iloc[:, :pool_size]
    if window == "15min":
        return selected.iloc[0]
    if window == "1h":
        return selected.iloc[:4].sum(axis=0) * 0.25
    if window == "24h":
        return selected.iloc[:96].sum(axis=0) * 0.25
    raise ValueError(window)


def trace_statistics(
    frame: pd.DataFrame, populations: list[int], seed: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, object]] = []
    mappings: list[pd.DataFrame] = []
    for population in populations:
        aggregate_15min, mapping = build_virtual_aggregate(
            frame, target_meters=population, seed=seed
        )
        mappings.append(mapping.assign(population=population))
        windows = {
            "15min": (aggregate_15min, "kW"),
            "1h": (aggregate_15min.resample("1h").sum(min_count=1) * 0.25, "kWh"),
            "24h": (aggregate_15min.resample("24h").sum(min_count=1) * 0.25, "kWh"),
        }
        for window, (series, unit) in windows.items():
            rows.append(
                {
                    "population": population,
                    "window": window,
                    "query_count": int(len(series)),
                    "mean_value": float(series.mean()),
                    "p50_value": float(series.quantile(0.50)),
                    "p95_value": float(series.quantile(0.95)),
                    "peak_value": float(series.max()),
                    "unit": unit,
                    "observed_meter_count": min(population, frame.shape[1]),
                    "virtual_meter_count": max(0, population - frame.shape[1]),
                    "trace_mode": (
                        "observed" if population <= frame.shape[1]
                        else "deterministic-trace-expanded"
                    ),
                }
            )
    return pd.DataFrame(rows), pd.concat(mappings, ignore_index=True)


def run_worker(command: list[str], timeout: int = 180) -> None:
    subprocess.run(command, check=True, timeout=timeout)


def main() -> int:
    args = parse_args()
    if args.batches <= 0 or args.repetitions_per_batch <= 0:
        raise SystemExit("batches and repetitions-per-batch must be positive")
    output = args.output
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    batch_dir = output / "batches"
    batch_dir.mkdir()

    frame = load_electricity_load_diagrams(
        args.dataset, start=args.start, end=args.end
    )
    print(f"Loaded {frame.shape[0]} intervals and {frame.shape[1]} active clients", flush=True)

    analysis = analyze_trace(frame, feeder_size=50, top_clients=40)
    analysis.aggregate_timeseries.to_csv(output / "aggregate_timeseries.csv", index=False)
    analysis.diurnal_profile.to_csv(output / "diurnal_profile.csv", index=False)
    analysis.customer_statistics.to_csv(output / "customer_statistics.csv", index=False)
    analysis.load_shape_matrix.to_csv(output / "load_shape_matrix.csv", index=False)
    analysis.feeder_profile.to_csv(output / "feeder_profile.csv", index=False)

    trace_stats, population_map = trace_statistics(frame, args.populations, args.seed)
    trace_stats.to_csv(output / "trace_statistics.csv", index=False)
    population_map.to_csv(output / "trace_population_map.csv", index=False)

    codec = FixedPointCodec(args.scale)
    encoded_values = {
        window: [codec.encode(float(value)) for value in window_values(frame, window, args.pool_size)]
        for window in ("15min", "1h", "24h")
    }
    inputs = {
        "scale": args.scale,
        "pool_size": args.pool_size,
        "encoded_values": encoded_values,
        "source_clients": frame.columns[: args.pool_size].astype(str).tolist(),
    }
    inputs_path = output / "benchmark_inputs.json"
    inputs_path.write_text(json.dumps(inputs, indent=2), encoding="utf-8")

    worker = Path(__file__).resolve().parent / "ami_benchmark_worker.py"
    ingestion_files: list[Path] = []
    online_files: list[Path] = []
    correctness_files: list[Path] = []

    for bits in args.bits:
        for window in ("15min", "1h", "24h"):
            for batch_index in range(args.batches):
                target = batch_dir / f"ingestion_{bits}_{window}_b{batch_index}.csv"
                run_worker(
                    [
                        sys.executable,
                        str(worker),
                        "--task", "ingestion",
                        "--inputs", str(inputs_path),
                        "--keys", str(args.keys),
                        "--bits", str(bits),
                        "--window", window,
                        "--batch-index", str(batch_index),
                        "--repetitions", str(args.repetitions_per_batch),
                        "--warmups", str(args.warmups),
                        "--output", str(target),
                    ]
                )
                ingestion_files.append(target)
                print(f"ingestion {bits} {window} batch {batch_index + 1}/{args.batches}", flush=True)

        for population in args.populations:
            for batch_index in range(args.batches):
                target = batch_dir / f"online_{bits}_{population}_b{batch_index}.csv"
                run_worker(
                    [
                        sys.executable,
                        str(worker),
                        "--task", "online",
                        "--inputs", str(inputs_path),
                        "--keys", str(args.keys),
                        "--bits", str(bits),
                        "--population", str(population),
                        "--batch-index", str(batch_index),
                        "--repetitions", str(args.repetitions_per_batch),
                        "--warmups", str(args.warmups),
                        "--output", str(target),
                    ],
                    timeout=240,
                )
                online_files.append(target)
                correctness_files.append(target.with_suffix(".correctness.json"))
                print(f"online {bits} {population} batch {batch_index + 1}/{args.batches}", flush=True)

    ingestion = pd.concat([pd.read_csv(path) for path in ingestion_files], ignore_index=True)
    online = pd.concat([pd.read_csv(path) for path in online_files], ignore_index=True)
    correctness = pd.DataFrame(
        [json.loads(path.read_text(encoding="utf-8")) for path in correctness_files]
    )
    ingestion.to_csv(output / "ingestion_latency.csv", index=False)
    online.to_csv(output / "online_latency.csv", index=False)
    correctness.to_csv(output / "correctness.csv", index=False)
    latency_summary(ingestion).to_csv(output / "ingestion_latency_summary.csv", index=False)
    latency_summary(online).to_csv(output / "online_latency_summary.csv", index=False)

    total_repetitions = args.batches * args.repetitions_per_batch
    lifecycle_raw = benchmark_lifecycle_operations(
        args.populations, repetitions=total_repetitions
    )
    lifecycle_raw.to_csv(output / "lifecycle_raw.csv", index=False)
    latency_summary(lifecycle_raw).to_csv(output / "lifecycle_summary.csv", index=False)

    attacks = [row.__dict__ for row in run_ami_attack_regressions(min(args.bits))]
    pd.DataFrame(attacks).rename(columns={"attack_id": "attack"}).to_csv(
        output / "attack_regressions.csv", index=False
    )
    (output / "attack_regressions.json").write_text(
        json.dumps(attacks, indent=2), encoding="utf-8"
    )

    if not args.artifact_sizes.exists():
        raise FileNotFoundError(
            f"artifact-size reference not found: {args.artifact_sizes}"
        )
    sizes = pd.read_csv(args.artifact_sizes)
    release_mode = build_mode_comparison(
        sizes,
        populations=args.populations,
        bits=args.bits,
        thresholds=["1/1", "2/3", "3/5"],
    ).rename(columns={"exposed_item_openings": "disclosed_item_openings"})
    release_mode.to_csv(output / "release_mode_comparison.csv", index=False)

    figures = generate_publication_figures(output, output / "figures")

    try:
        import gmpy2
        gmp_version = gmpy2.version()
    except Exception:
        gmp_version = None
    try:
        import scienceplots
        scienceplots_version = getattr(scienceplots, "__version__", "installed")
    except Exception:
        scienceplots_version = None

    manifest = {
        "dataset": DatasetSpec.uci_electricity_load_diagrams().to_dict(),
        "dataset_sha256": file_sha256(args.dataset),
        "selected_start": str(frame.index.min()),
        "selected_end": str(frame.index.max()),
        "intervals": int(frame.shape[0]),
        "active_observed_clients": int(frame.shape[1]),
        "populations": args.populations,
        "bits": args.bits,
        "windows": ["15min", "1h", "24h"],
        "batches": args.batches,
        "repetitions_per_batch": args.repetitions_per_batch,
        "total_repetitions": total_repetitions,
        "warmups_per_batch": args.warmups,
        "pool_size": args.pool_size,
        "fixed_point_scale": args.scale,
        "seed": args.seed,
        "process_isolation": (
            "Each 10-repetition batch ran in a fresh process; raw batch files are retained."
        ),
        "online_workload_disclosure": (
            "Online aggregation cycles a real-trace-derived pool of valid Paillier ciphertexts; "
            "offline ProtectReading is measured separately."
        ),
        "virtual_population_disclosure": (
            "Populations above the observed client count are deterministic trace-driven virtual meters; "
            "trace_population_map.csv records every source, scale and day shift."
        ),
        "all_correct": bool(correctness["matches_plaintext"].all()),
        "all_attacks_rejected": bool(all(row["rejected"] for row in attacks)),
        "figure_files": [str(path.relative_to(output)) for path in figures],
        "python": sys.version,
        "platform": platform.platform(),
        "gmpy2": gmp_version,
        "scienceplots": scienceplots_version,
        "publication_eligible": True,
    }
    (output / "experiment_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
