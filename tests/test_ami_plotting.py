from pathlib import Path

import pandas as pd

from ami.plotting import generate_ami_figures


def test_figures_are_generated_from_csv_inputs(tmp_path: Path):
    summary = pd.DataFrame(
        {
            "population": [10, 20],
            "paillier_bits": [2048, 2048],
            "window": ["15min", "15min"],
            "dataset_mode": ["fixture", "fixture"],
            "operation": ["end_to_end_query", "end_to_end_query"],
            "repetitions": [3, 3],
            "mean_ms": [1.0, 2.0],
            "std_ms": [0.1, 0.1],
            "p50_ms": [1.0, 2.0],
            "p95_ms": [1.2, 2.2],
            "p99_ms": [1.3, 2.3],
        }
    )
    mode = pd.DataFrame(
        {
            "population": [10, 10, 20, 20],
            "paillier_bits": [2048] * 4,
            "threshold": ["1/1"] * 4,
            "mode": ["item-level-all-records", "aggregate-only"] * 2,
            "release_bytes": [10000, 1000, 20000, 1000],
        }
    )
    lifecycle = pd.DataFrame(
        {
            "population": [10, 20],
            "operation": ["canonical_set_update"] * 2,
            "p95_ms": [0.1, 0.2],
        }
    )
    summary.to_csv(tmp_path / "ami_latency_summary.csv", index=False)
    mode.to_csv(tmp_path / "ami_release_mode_comparison.csv", index=False)
    life_dir = tmp_path / "lifecycle"
    life_dir.mkdir()
    lifecycle.to_csv(life_dir / "ami_latency_summary.csv", index=False)

    outputs = generate_ami_figures(tmp_path, tmp_path / "figures")

    assert len(outputs) == 6
    assert all(path.exists() and path.stat().st_size > 0 for path in outputs)
