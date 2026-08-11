from pathlib import Path

import pandas as pd

from ami.artifacts import write_raw_and_summary


def test_writes_raw_measurements_and_quantile_summary(tmp_path: Path):
    rows = pd.DataFrame(
        {
            "operation": ["aggregate"] * 5,
            "population": [100] * 5,
            "latency_ms": [1.0, 2.0, 3.0, 4.0, 10.0],
        }
    )
    paths = write_raw_and_summary(rows, tmp_path)

    assert paths.raw_csv.exists()
    assert paths.summary_csv.exists()
    summary = pd.read_csv(paths.summary_csv)
    assert summary.loc[0, "p50_ms"] == 3.0
    assert summary.loc[0, "p95_ms"] > summary.loc[0, "p50_ms"]
    assert summary.loc[0, "p99_ms"] >= summary.loc[0, "p95_ms"]
