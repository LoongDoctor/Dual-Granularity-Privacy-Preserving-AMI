from itertools import combinations
from pathlib import Path
import shutil
import subprocess

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

from ami.publication_plotting import (
    ATTACK_GUARD_ORDER,
    ATTACK_ORDER,
    build_attack_guard_matrix,
    build_system_tradeoff_rows,
    generate_publication_figures,
    plot_attack_guard_matrix,
    plot_system_baseline_tradeoff,
)


SYSTEM_COLUMNS = [
    "architecture",
    "paths",
    "storage_mb",
    "release_bytes",
    "component_openings_exposed",
    "state_domains",
    "bounded_record_support",
]


def _system_rows() -> pd.DataFrame:
    return pd.DataFrame(
        [
            ("Fixed aggregate", 1, 5.12, 1_330, 0, 1, "No"),
            ("Per-meter then sum", 1, 18.42, 13_300_000, 10_000, 10_000, "Yes"),
            ("Dual path", 2, 23.54, 1_330, 0, 2, "Yes"),
            ("Proposed", 1, 18.42, 1_330, 0, 1, "Yes"),
        ],
        columns=SYSTEM_COLUMNS,
    )


def _attack_rows() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "attack": [
                "cross-meter",
                "cross-feeder",
                "cross-window",
                "cross-purpose",
                "item-to-aggregate",
                "aggregate-to-item",
                "aggregate-set-substitution",
                "stale-epoch-replay",
            ],
            "rejected": [True] * 8,
        }
    )


def test_system_tradeoff_rows_match_the_archived_accounting_table() -> None:
    actual = build_system_tradeoff_rows(_system_rows())
    expected = pd.DataFrame(
        [
            ("Fixed aggregate", 1, 5.12, 0.00133, 0, 1, False),
            ("Per-meter then sum", 1, 18.42, 13.3, 10_000, 10_000, True),
            ("Dual path", 2, 23.54, 0.00133, 0, 2, True),
            ("Proposed", 1, 18.42, 0.00133, 0, 1, True),
        ],
        columns=[
            "architecture",
            "paths",
            "storage_mb",
            "release_mb",
            "openings_exposed",
            "states",
            "bounded_item_mode",
        ],
    )
    pd.testing.assert_frame_equal(actual, expected)


def test_attack_guard_matrix_has_one_first_rejecting_guard_per_case() -> None:
    matrix = build_attack_guard_matrix(_attack_rows())

    assert tuple(matrix.index) == ATTACK_ORDER
    assert tuple(matrix.columns) == ATTACK_GUARD_ORDER
    np.testing.assert_array_equal(matrix.sum(axis=1).to_numpy(), np.ones(8, dtype=int))
    assert matrix.loc["cross-meter", "Context binding"] == 1
    assert matrix.loc["item-to-aggregate", "Mode binding"] == 1
    assert matrix.loc["aggregate-set-substitution", "Set integrity"] == 1
    assert matrix.loc["stale-epoch-replay", "Epoch freshness"] == 1


def test_attack_guard_matrix_rejects_an_accepted_case() -> None:
    attacks = _attack_rows()
    attacks.loc[attacks["attack"] == "cross-meter", "rejected"] = False

    with pytest.raises(ValueError, match="all attack cases must be rejected"):
        build_attack_guard_matrix(attacks)


def test_system_tradeoff_plot_encodes_storage_release_and_bounded_access() -> None:
    rows = build_system_tradeoff_rows(_system_rows())
    figure = plot_system_baseline_tradeoff(rows)
    try:
        axis = figure.axes[0]
        assert axis.get_xscale() == "linear"
        assert axis.get_yscale() == "log"
        assert axis.get_xlabel() == "Modeled storage (MB)"
        assert axis.get_ylabel() == "Modeled release communication (MB)"

        marks = {
            collection.get_gid(): collection
            for collection in axis.collections
            if collection.get_gid() and collection.get_gid().startswith("architecture:")
        }
        assert len(marks) == 4
        assert "architecture:Fixed aggregate:bounded:no" in marks
        assert "architecture:Proposed:bounded:yes" in marks

        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        labels = [text for text in axis.texts if "openings" in text.get_text()]
        assert len(labels) == 4
        for first, second in combinations(labels, 2):
            assert not first.get_window_extent(renderer).overlaps(
                second.get_window_extent(renderer)
            )
    finally:
        plt.close(figure)


def test_attack_guard_plot_has_eight_cases_and_four_guard_columns() -> None:
    matrix = build_attack_guard_matrix(_attack_rows())
    figure = plot_attack_guard_matrix(matrix)
    try:
        axis = figure.axes[0]
        labels = tuple(label.get_text().replace("\n", " ") for label in axis.get_xticklabels())
        assert labels == ATTACK_GUARD_ORDER
        assert len(axis.get_yticklabels()) == 8
        marks = next(
            collection
            for collection in axis.collections
            if collection.get_gid() == "first-rejecting-guards"
        )
        assert marks.get_offsets().shape == (8, 2)
    finally:
        plt.close(figure)


def test_publication_figures_are_generated_with_scienceplot_inputs(tmp_path: Path):
    pd.DataFrame({
        'population':[50,100,50,100],
        'window':['15min','15min','1h','1h'],
        'mean_value':[1,2,3,4],
        'p95_value':[2,3,4,5],
        'peak_value':[3,4,5,6],
        'unit':['kW','kW','kWh','kWh'],
    }).to_csv(tmp_path/'trace_statistics.csv',index=False)
    pd.DataFrame({
        'paillier_bits':[2048,2048,3072,3072],
        'window':['15min','1h','15min','1h'],
        'repetition':[0,0,0,0],
        'operation':['protect_reading_paillier']*4,
        'latency_ms':[10,11,20,21],
    }).to_csv(tmp_path/'ingestion_latency.csv',index=False)
    rows=[]
    for bits in [2048,3072]:
        for pop in [50,100]:
            for rep in range(3):
                rows += [
                    {'paillier_bits':bits,'population':pop,'repetition':rep,'operation':'ciphertext_aggregate','latency_ms':pop/10},
                    {'paillier_bits':bits,'population':pop,'repetition':rep,'operation':'randomness_aggregate','latency_ms':pop/20},
                    {'paillier_bits':bits,'population':pop,'repetition':rep,'operation':'aggregate_open','latency_ms':bits/1000},
                    {'paillier_bits':bits,'population':pop,'repetition':rep,'operation':'online_aggregate_query','latency_ms':pop/8+bits/1000},
                ]
    pd.DataFrame(rows).to_csv(tmp_path/'online_latency.csv',index=False)
    pd.DataFrame({
        'population':[50,50,100,100],
        'paillier_bits':[2048]*4,
        'threshold':['2/3']*4,
        'mode':['item-level-all-records','aggregate-only']*2,
        'release_bytes':[50000,1000,100000,1000],
        'disclosed_item_openings':[50,0,100,0],
    }).to_csv(tmp_path/'release_mode_comparison.csv',index=False)
    pd.DataFrame({
        'population':[50,100,50,100],
        'operation':['meter_join','meter_join','epoch_revoke','epoch_revoke'],
        'p95_ms':[.1,.2,.2,.3],
    }).to_csv(tmp_path/'lifecycle_summary.csv',index=False)
    _attack_rows().to_csv(tmp_path / "attack_regressions.csv", index=False)
    _system_rows().to_csv(tmp_path / "system_baseline_tradeoff.csv", index=False)

    outputs=generate_publication_figures(tmp_path,tmp_path/'figures')
    assert len(outputs) >= 16
    assert all(path.exists() and path.stat().st_size > 0 for path in outputs)
    names = {path.name for path in outputs}
    assert "fig_system_baseline_tradeoff.pdf" in names
    assert "fig_system_baseline_tradeoff.png" in names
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
