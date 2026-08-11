#!/usr/bin/env python3
"""Run the TSG AMI trace-driven experiment pipeline.

Development fixture results are explicitly labelled and MUST NOT be reported as
real smart-meter evidence.  Submission runs require the official UCI archive or
its extracted LD2011_2014.txt member.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform
import shutil
import sys

import pandas as pd

from ami.artifacts import write_raw_and_summary
from ami.benchmark import run_paillier_trace_benchmark
from ami.dataset import DatasetSpec, load_electricity_load_diagrams
from ami.lifecycle import benchmark_lifecycle_operations
from ami.mode_comparison import build_mode_comparison
from ami.security_regression import run_ami_attack_regressions


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--development-fixture", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--max-clients", type=int)
    parser.add_argument("--populations", type=int, nargs="+")
    parser.add_argument("--bits", type=int, nargs="+")
    parser.add_argument("--repetitions", type=int)
    parser.add_argument("--scale", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--skip-security", action="store_true")
    parser.add_argument(
        "--artifact-sizes",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "results" / "reference_run" / "lower_layer" / "artifact_sizes.csv",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if bool(args.dataset) == bool(args.development_fixture):
        raise SystemExit("choose exactly one of --dataset or --development-fixture")

    root = Path(__file__).resolve().parents[1]
    if args.development_fixture:
        source = root / "data" / "fixture" / "synthetic_uci_format_fixture.txt"
        populations = args.populations or [8, 16, 32]
        bits = args.bits or [1024]
        repetitions = args.repetitions or 5
        dataset_mode = "synthetic-development-fixture-not-for-publication"
    else:
        source = args.dataset
        populations = args.populations or [50, 100, 500, 1000, 5000, 10000]
        bits = args.bits or [2048, 3072]
        repetitions = args.repetitions or 30
        dataset_mode = "uci-observed-and-deterministic-trace-expanded"

    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    spec = DatasetSpec.uci_electricity_load_diagrams()
    frame = load_electricity_load_diagrams(
        source,
        start=args.start,
        end=args.end,
        max_clients=args.max_clients,
    )
    result = run_paillier_trace_benchmark(
        frame,
        populations=populations,
        bit_sizes=bits,
        repetitions=repetitions,
        scale=args.scale,
        seed=args.seed,
        windows=["15min", "1h", "24h"],
        dataset_mode=dataset_mode,
    )
    paths = write_raw_and_summary(result.measurements, output)
    result.correctness.to_csv(output / "ami_correctness.csv", index=False)
    result.population_map.to_csv(output / "trace_population_map.csv", index=False)

    lifecycle = benchmark_lifecycle_operations(populations, repetitions=repetitions)
    lifecycle_paths = write_raw_and_summary(lifecycle, output / "lifecycle")

    lower_layer_sizes = args.artifact_sizes
    if lower_layer_sizes.exists():
        size_frame = pd.read_csv(lower_layer_sizes)
        supported_bits = [bit for bit in bits if bit in {2048, 3072}]
        if not supported_bits and args.development_fixture:
            supported_bits = [2048]
        mode_table = build_mode_comparison(
            size_frame,
            populations=populations,
            bits=supported_bits,
            thresholds=["1/1", "2/3", "3/5"],
        )
        mode_table.to_csv(output / "ami_release_mode_comparison.csv", index=False)

    attacks = []
    if not args.skip_security:
        security_bits = 1024 if args.development_fixture else min(bits)
        attacks = [item.__dict__ for item in run_ami_attack_regressions(security_bits)]
        (output / "ami_attack_regressions.json").write_text(
            json.dumps(attacks, indent=2), encoding="utf-8"
        )
        pd.DataFrame(attacks).to_csv(output / "ami_attack_regressions.csv", index=False)

    manifest = {
        "dataset": spec.to_dict(),
        "dataset_mode": dataset_mode,
        "source_path": str(source),
        "selected_rows": len(frame),
        "observed_clients_loaded": frame.shape[1],
        "selected_start": frame.index.min().isoformat(),
        "selected_end": frame.index.max().isoformat(),
        "population_targets": populations,
        "paillier_bits": bits,
        "windows": ["15min", "1h", "24h"],
        "repetitions": repetitions,
        "fixed_point_scale": args.scale,
        "trace_expansion_seed": args.seed,
        "virtual_population_disclosure": (
            "Targets exceeding the observed client count are deterministic "
            "trace-driven virtual meters and are never described as independently "
            "observed customers. See trace_population_map.csv."
        ),
        "publication_eligible": not args.development_fixture,
        "python": sys.version,
        "platform": platform.platform(),
        "raw_measurements": paths.raw_csv.name,
        "summary": paths.summary_csv.name,
        "lifecycle_raw_measurements": str(lifecycle_paths.raw_csv.relative_to(output)),
        "lifecycle_summary": str(lifecycle_paths.summary_csv.relative_to(output)),
        "all_correct": bool(result.correctness["matches_plaintext"].all()),
        "all_attacks_rejected": bool(attacks) and all(row["rejected"] for row in attacks),
    }
    (output / "experiment_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )

    # Lower-layer artifact sizes are archived under results/reference_run/.

    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
