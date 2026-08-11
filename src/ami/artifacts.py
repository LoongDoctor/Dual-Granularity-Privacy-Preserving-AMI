"""Raw measurement and summary artifact writers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd


@dataclass(frozen=True)
class ArtifactPaths:
    raw_csv: Path
    summary_csv: Path


def write_raw_and_summary(rows: pd.DataFrame, output: str | Path) -> ArtifactPaths:
    required = {"operation", "population", "latency_ms"}
    missing = required - set(rows.columns)
    if missing:
        raise ValueError(f"missing measurement fields: {sorted(missing)}")
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=True)
    raw_path = directory / "ami_raw_measurements.csv"
    summary_path = directory / "ami_latency_summary.csv"
    rows.to_csv(raw_path, index=False)
    grouping = [column for column in rows.columns if column not in {"latency_ms", "repetition"}]
    grouped = rows.groupby(grouping, dropna=False)["latency_ms"]
    summary = grouped.agg(
        repetitions="count",
        mean_ms="mean",
        std_ms="std",
        p50_ms=lambda series: series.quantile(0.50),
        p95_ms=lambda series: series.quantile(0.95),
        p99_ms=lambda series: series.quantile(0.99),
    ).reset_index()
    summary.to_csv(summary_path, index=False)
    return ArtifactPaths(raw_csv=raw_path, summary_csv=summary_path)
