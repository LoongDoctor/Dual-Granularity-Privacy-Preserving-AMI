#!/usr/bin/env python3
"""Validate the immutable experiment evidence shipped with the repository."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from typing import Iterable


class VerificationError(RuntimeError):
    """Raised when archived evidence is missing or internally inconsistent."""


PAPER_FIGURES = (
    "fig_attack_regression",
    "fig_complete_issuance_ecdf",
    "fig_complete_issuance_scaling",
    "fig_dr_verification_case",
    "fig_lifecycle_heatmap",
    "fig_release_path_ablation",
    "fig_system_baseline_tradeoff",
)


def _require(path: Path) -> Path:
    if not path.is_file():
        raise VerificationError(f"missing required file: {path}")
    return path


def _rows(path: Path) -> list[dict[str, str]]:
    with _require(path).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def _truthy(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes"}


def _hash(path: Path) -> str:
    digest = sha256()
    with _require(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _assert_close(actual: float, expected: float, label: str, tolerance: float = 1e-6) -> None:
    if abs(actual - expected) > tolerance:
        raise VerificationError(f"{label}: expected {expected}, observed {actual}")


def _one(rows: Iterable[dict[str, str]], **filters: object) -> dict[str, str]:
    matches = [
        row
        for row in rows
        if all(str(row.get(column)) == str(value) for column, value in filters.items())
    ]
    if len(matches) != 1:
        raise VerificationError(f"expected one row for {filters}, observed {len(matches)}")
    return matches[0]


def verify_reference_run(repository_root: str | Path) -> dict[str, object]:
    """Verify counts, correctness flags, selected metrics, and paper-figure bytes."""

    root = Path(repository_root).resolve()
    reference = root / "results" / "reference_run"
    complete = reference / "expert_stage"
    paper_figures = root / "paper_artifacts" / "figures"

    raw = _rows(complete / "complete_issuance_raw.csv")
    if len(raw) != 720:
        raise VerificationError(f"complete issuance: expected 720 rows, observed {len(raw)}")
    groups: dict[tuple[str, str, str], int] = {}
    for row in raw:
        key = (row["strategy"], row["population"], row["paillier_bits"])
        groups[key] = groups.get(key, 0) + 1
        if not _truthy(row["correct"]):
            raise VerificationError(f"incorrect complete issuance row: {key}")
        if row["recovered_plaintext"] != row["expected_plaintext"]:
            raise VerificationError(f"plaintext mismatch in complete issuance row: {key}")
    if len(groups) != 24 or set(groups.values()) != {30}:
        raise VerificationError(f"complete issuance grouping mismatch: {groups}")

    summary = _rows(complete / "complete_issuance_summary.csv")
    if len(summary) != 24:
        raise VerificationError(f"complete summary: expected 24 rows, observed {len(summary)}")
    selected_metrics = (
        ("ad-hoc", 10000, 2048, 651.0065725, 691.9423906),
        ("ad-hoc", 10000, 3072, 1259.8205275, 1313.01309685),
        ("periodic-accumulator", 10000, 2048, 20.6073625, 23.5420189),
        ("periodic-accumulator", 10000, 3072, 40.3368195, 43.00977525),
    )
    for strategy, population, bits, expected_p50, expected_p95 in selected_metrics:
        row = _one(
            summary,
            strategy=strategy,
            population=population,
            paillier_bits=bits,
        )
        _assert_close(float(row["p50_ms"]), expected_p50, f"{strategy}/{bits} P50")
        _assert_close(float(row["p95_ms"]), expected_p95, f"{strategy}/{bits} P95")

    correctness = _rows(reference / "correctness.csv")
    if len(correctness) != 36 or not all(
        _truthy(row["matches_plaintext"]) for row in correctness
    ):
        raise VerificationError("base correctness evidence is incomplete or contains a mismatch")

    attacks = _rows(reference / "attack_regressions.csv")
    if len(attacks) != 8 or not all(_truthy(row["rejected"]) for row in attacks):
        raise VerificationError("attack-regression evidence is incomplete or contains acceptance")

    expected_row_counts = {
        "online_latency_rows": (reference / "online_latency.csv", 1440),
        "ingestion_latency_rows": (reference / "ingestion_latency.csv", 180),
        "lifecycle_rows": (reference / "lifecycle_raw.csv", 720),
        "trace_population_rows": (reference / "trace_population_map.csv", 16650),
    }
    observed_row_counts: dict[str, int] = {}
    for label, (path, expected_count) in expected_row_counts.items():
        observed_count = len(_rows(path))
        if observed_count != expected_count:
            raise VerificationError(
                f"{path.name}: expected {expected_count} rows, observed {observed_count}"
            )
        observed_row_counts[label] = observed_count

    batch_files = [path for path in (reference / "batches").iterdir() if path.is_file()]
    if len(batch_files) != 90:
        raise VerificationError(f"archived batches: expected 90 files, observed {len(batch_files)}")

    manifest_path = _require(reference / "experiment_manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("dataset_sha256") != "f6c4d0e0df12ecdb9ea008dd6eef3518adb52c559d04a9bac2e1b81dcfc8d4e1":
        raise VerificationError("dataset checksum in experiment manifest is unexpected")
    if manifest.get("intervals") != 2976 or manifest.get("active_observed_clients") != 361:
        raise VerificationError("dataset slice metadata in experiment manifest is unexpected")

    reference_locations = {
        "fig_attack_regression": reference / "figures",
        "fig_lifecycle_heatmap": reference / "figures",
        "fig_complete_issuance_ecdf": complete / "figures",
        "fig_complete_issuance_scaling": complete / "figures",
        "fig_dr_verification_case": complete / "figures",
        "fig_release_path_ablation": complete / "figures",
        "fig_system_baseline_tradeoff": complete / "figures",
    }
    for stem in PAPER_FIGURES:
        for extension in ("pdf", "png"):
            packaged = paper_figures / f"{stem}.{extension}"
            archived = reference_locations[stem] / f"{stem}.{extension}"
            if _hash(packaged) != _hash(archived):
                raise VerificationError(f"paper figure differs from archived output: {packaged.name}")

    report: dict[str, object] = {
        "status": "PASS",
        "complete_issuance_rows": len(raw),
        "complete_issuance_configurations": len(groups),
        "base_correctness_batches": len(correctness),
        "attack_regressions": len(attacks),
        "paper_figure_files": len(PAPER_FIGURES) * 2,
        "archived_batch_files": len(batch_files),
        "dataset_intervals": manifest["intervals"],
        "active_observed_clients": manifest["active_observed_clients"],
        **observed_row_counts,
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "repository_root",
        nargs="?",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    args = parser.parse_args()
    try:
        report = verify_reference_run(args.repository_root)
    except VerificationError as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2))
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
