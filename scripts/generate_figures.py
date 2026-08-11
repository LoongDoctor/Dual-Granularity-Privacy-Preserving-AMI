#!/usr/bin/env python3
"""Generate complete-path performance figures from archived CSV files."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

try:
    import scienceplots  # noqa: F401

    STYLE = ["science", "ieee", "no-latex", "grid"]
except ImportError:
    STYLE = ["default"]

from ami.publication_plotting import (
    plot_complete_issuance_ecdf,
    plot_release_path_ablation,
)


PDF_EXPORT_STYLE = {"pdf.fonttype": 42, "ps.fonttype": 42}


def save_figure(figure: plt.Figure, base: Path) -> None:
    with plt.rc_context(PDF_EXPORT_STYLE):
        for extension in ("pdf", "png"):
            figure.savefig(
                base.with_suffix(f".{extension}"),
                bbox_inches="tight",
                dpi=300,
            )
    plt.close(figure)


def plot_complete_issuance_scaling(summary: pd.DataFrame) -> plt.Figure:
    with plt.style.context(STYLE):
        figure, axis = plt.subplots(figsize=(3.4, 2.55))
        markers = ("o", "s", "^", "D")
        marker_index = 0
        for bits in sorted(summary["paillier_bits"].unique()):
            for strategy in ("ad-hoc", "periodic-accumulator"):
                rows = summary[
                    (summary["paillier_bits"] == bits)
                    & (summary["strategy"] == strategy)
                ].sort_values("population")
                if rows.empty:
                    continue
                label = f"{bits}, {'ad hoc' if strategy == 'ad-hoc' else 'periodic'}"
                marker = markers[marker_index % len(markers)]
                axis.plot(
                    rows.population,
                    rows.p50_ms,
                    marker=marker,
                    label=f"{label} P50",
                )
                axis.plot(
                    rows.population,
                    rows.p95_ms,
                    marker=marker,
                    linestyle="--",
                    label=f"{label} P95",
                )
                marker_index += 1
        axis.set_xscale("log")
        axis.set_yscale("log")
        axis.set_xlabel("Meter population")
        axis.set_ylabel("Complete release latency (ms)")
        axis.legend(fontsize=5.3, ncol=2)
    return figure


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--core-summary",
        type=Path,
        help="Optional online_latency_summary.csv for the release-path comparison.",
    )
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    raw = pd.read_csv(args.raw)
    summary = pd.read_csv(args.summary)

    save_figure(
        plot_complete_issuance_scaling(summary),
        args.output / "fig_complete_issuance_scaling",
    )
    save_figure(
        plot_complete_issuance_ecdf(raw),
        args.output / "fig_complete_issuance_ecdf",
    )

    figure_count = 2
    if args.core_summary and args.core_summary.exists():
        save_figure(
            plot_release_path_ablation(summary, pd.read_csv(args.core_summary)),
            args.output / "fig_release_path_ablation",
        )
        figure_count += 1

    print(f"generated {figure_count} figure pairs in {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
