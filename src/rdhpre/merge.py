"""Merge independently archived benchmark runs into one publication dataset."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

import pandas as pd

from .statistics import summarize_samples

CSV_FILES = ("raw_timings.csv", "artifact_sizes.csv")
GROUP_COLUMNS = (
    "scheme",
    "operation",
    "paillier_bits",
    "threshold",
    "shares",
    "aggregate_size",
)


def _summarize_raw(raw: pd.DataFrame, bootstrap_rounds: int = 2000) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for group_values, group in raw.groupby(list(GROUP_COLUMNS), dropna=False, sort=True):
        row = dict(zip(GROUP_COLUMNS, group_values))
        row.update(
            summarize_samples(
                group["duration_ms"].tolist(),
                bootstrap_rounds=bootstrap_rounds,
                seed=20260714,
            )
        )
        rows.append(row)
    return pd.DataFrame(rows)


def merge_result_directories(run_directories: Iterable[Path], output: Path) -> None:
    runs = [Path(path) for path in run_directories]
    if not runs:
        raise ValueError("at least one benchmark directory is required")
    required = (*CSV_FILES, "summary_timings.csv", "environment.json")
    for run in runs:
        missing = [name for name in required if not (run / name).is_file()]
        if missing:
            raise FileNotFoundError(f"{run}: missing {', '.join(missing)}")

    output.mkdir(parents=True, exist_ok=True)
    raw = pd.concat([pd.read_csv(run / "raw_timings.csv") for run in runs], ignore_index=True)
    raw = raw.drop_duplicates().reset_index(drop=True)
    raw.to_csv(output / "raw_timings.csv", index=False)
    _summarize_raw(raw).to_csv(output / "summary_timings.csv", index=False)

    sizes = pd.concat([pd.read_csv(run / "artifact_sizes.csv") for run in runs], ignore_index=True)
    sizes.drop_duplicates().reset_index(drop=True).to_csv(output / "artifact_sizes.csv", index=False)

    environments = [
        {
            "name": run.name,
            "path": str(run.resolve()),
            "environment": json.loads((run / "environment.json").read_text(encoding="utf-8")),
        }
        for run in runs
    ]
    manifest = {
        "format": "RD-HPRE merged benchmark manifest v1",
        "runs": environments,
        "notes": [
            "Raw CSV rows are concatenated without numerical transformation.",
            "Duplicate rows, if any, are removed by exact row equality.",
            "Summary statistics are recomputed from merged raw samples.",
            "Bootstrap 95% intervals are reported separately for the sample mean and median.",
            "Each source run retains its original environment metadata below.",
        ],
    }
    (output / "environment.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
