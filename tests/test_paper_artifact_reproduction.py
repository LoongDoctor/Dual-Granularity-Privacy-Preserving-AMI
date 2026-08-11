from pathlib import Path
import shutil
import subprocess
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ami.publication_plotting import (
    plot_complete_issuance_ecdf,
    plot_release_path_ablation,
)
from scripts.reproduce_paper_artifacts import (
    compute_dr_case_profiles,
    generate_paper_artifacts,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _legend_overlaps_data(figure: plt.Figure) -> bool:
    figure.canvas.draw()
    axis = figure.axes[0]
    legend_box = axis.get_legend().get_window_extent(figure.canvas.get_renderer())
    samples = np.linspace(0.0, 1.0, 201)
    for line in axis.lines:
        vertices = line.get_path().transformed(line.get_transform()).vertices
        for start, end in zip(vertices[:-1], vertices[1:]):
            points = start[None, :] + samples[:, None] * (end - start)[None, :]
            inside = (
                (points[:, 0] >= legend_box.x0)
                & (points[:, 0] <= legend_box.x1)
                & (points[:, 1] >= legend_box.y0)
                & (points[:, 1] <= legend_box.y1)
            )
            if inside.any():
                return True
    return False


def _write_small_uci_fixture(path: Path) -> None:
    timestamps = pd.date_range("2013-12-31 00:00:00", "2014-01-22 23:45:00", freq="15min")
    prior_month_only = np.where(timestamps < pd.Timestamp("2014-01-01"), 500.0, 0.0)
    frame = pd.DataFrame(
        {
            "timestamp": timestamps.strftime("%Y-%m-%d %H:%M:%S"),
            "MT_000": prior_month_only,
            "MT_001": np.full(len(timestamps), 100.0),
            "MT_002": np.full(len(timestamps), 200.0),
        }
    )
    event = (timestamps >= pd.Timestamp("2014-01-22 17:00:00")) & (
        timestamps < pd.Timestamp("2014-01-22 19:00:00")
    )
    frame.loc[event, "MT_001"] = 80.0
    frame.loc[event, "MT_002"] = 180.0
    frame.to_csv(path, sep=";", decimal=",", index=False)


def test_compute_dr_case_profiles_uses_preceding_five_weekdays(tmp_path: Path) -> None:
    dataset = tmp_path / "fixture.csv"
    _write_small_uci_fixture(dataset)

    profiles, summary = compute_dr_case_profiles(dataset, portfolio_size=2)

    assert len(profiles) == 8
    assert profiles["baseline_kw"].tolist() == [300.0] * 8
    assert profiles["event_kw"].tolist() == [260.0] * 8
    assert summary == {
        "baseline_energy_mwh": 0.6,
        "event_energy_mwh": 0.52,
        "baseline_event_difference_mwh": 0.08,
    }


def test_release_path_legend_uses_the_clear_upper_left_region() -> None:
    reference = REPOSITORY_ROOT / "results" / "reference_run"
    summary = pd.read_csv(reference / "expert_stage" / "complete_issuance_summary.csv")
    core = pd.read_csv(reference / "online_latency_summary.csv")

    figure = plot_release_path_ablation(summary, core)
    try:
        figure.canvas.draw()
        axis = figure.axes[0]
        renderer = figure.canvas.get_renderer()
        legend_box = axis.get_legend().get_window_extent(renderer)
        axis_box = axis.get_window_extent(renderer)
        assert (legend_box.x0 - axis_box.x0) / axis_box.width <= 0.04
        assert (axis_box.y1 - legend_box.y1) / axis_box.height <= 0.04
        assert not _legend_overlaps_data(figure)
        assert [len(line.get_xdata()) for line in axis.lines] == [3] * 6
    finally:
        plt.close(figure)


def test_complete_issuance_ecdf_legend_is_clear_and_upper_centered() -> None:
    raw = pd.read_csv(
        REPOSITORY_ROOT
        / "results"
        / "reference_run"
        / "expert_stage"
        / "complete_issuance_raw.csv"
    )

    figure = plot_complete_issuance_ecdf(raw)
    try:
        figure.canvas.draw()
        axis = figure.axes[0]
        renderer = figure.canvas.get_renderer()
        legend_box = axis.get_legend().get_window_extent(renderer)
        axis_box = axis.get_window_extent(renderer)
        legend_center = legend_box.x0 + legend_box.width / 2
        axis_center = axis_box.x0 + axis_box.width / 2
        assert abs(legend_center - axis_center) / axis_box.width <= 0.03
        assert (axis_box.y1 - legend_box.y1) / axis_box.height <= 0.04
        assert not _legend_overlaps_data(figure)
        np.testing.assert_allclose(figure.get_size_inches(), (3.25, 2.45))
    finally:
        plt.close(figure)


def test_generate_paper_artifacts_rebuilds_six_non_dr_figures(tmp_path: Path) -> None:
    system_baseline = tmp_path / "system_baseline.csv"
    pd.DataFrame(
        [
            ("Fixed aggregate", 1, 5.12, 1330, 0, 1, "No"),
            ("Per-meter then sum", 1, 18.42, 13_300_000, 10_000, 10_000, "Yes"),
            ("Dual path", 2, 23.54, 1330, 0, 2, "Yes"),
            ("Proposed", 1, 18.42, 1330, 0, 1, "Yes"),
        ],
        columns=[
            "architecture",
            "paths",
            "storage_mb",
            "release_bytes",
            "component_openings_exposed",
            "state_domains",
            "bounded_record_support",
        ],
    ).to_csv(system_baseline, index=False)

    outputs = generate_paper_artifacts(
        base_root=REPOSITORY_ROOT / "results" / "reference_run",
        complete_root=REPOSITORY_ROOT / "results" / "reference_run" / "expert_stage",
        system_baseline_csv=system_baseline,
        output_dir=tmp_path / "figures",
    )

    pdf_names = {path.name for path in outputs if path.suffix == ".pdf"}
    assert pdf_names == {
        "fig_attack_regression.pdf",
        "fig_complete_issuance_ecdf.pdf",
        "fig_complete_issuance_scaling.pdf",
        "fig_lifecycle_heatmap.pdf",
        "fig_release_path_ablation.pdf",
        "fig_system_baseline_tradeoff.pdf",
    }
    system_table = (
        tmp_path / "figures" / "tables" / "table_system_baselines_10k.tex"
    ).read_text(encoding="utf-8")
    assert "Bounded item mode" in system_table
    assert "Diagnostics" not in system_table

    if shutil.which("pdffonts"):
        for path in outputs:
            if path.suffix != ".pdf":
                continue
            report = subprocess.run(
                ["pdffonts", str(path)],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
            assert "Type 3" not in report, path.name


def test_generate_figures_entry_point_rebuilds_complete_path_plots(
    tmp_path: Path,
) -> None:
    reference = REPOSITORY_ROOT / "results" / "reference_run"
    complete = reference / "expert_stage"
    completed = subprocess.run(
        [
            sys.executable,
            str(REPOSITORY_ROOT / "scripts" / "generate_figures.py"),
            "--raw",
            str(complete / "complete_issuance_raw.csv"),
            "--summary",
            str(complete / "complete_issuance_summary.csv"),
            "--core-summary",
            str(reference / "online_latency_summary.csv"),
            "--output",
            str(tmp_path),
        ],
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert {path.name for path in tmp_path.iterdir()} == {
        "fig_complete_issuance_scaling.pdf",
        "fig_complete_issuance_scaling.png",
        "fig_complete_issuance_ecdf.pdf",
        "fig_complete_issuance_ecdf.png",
        "fig_release_path_ablation.pdf",
        "fig_release_path_ablation.png",
    }
