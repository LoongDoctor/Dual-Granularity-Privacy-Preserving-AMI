#!/usr/bin/env python3
"""Rebuild the seven manuscript figures from archived results and UCI data."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

try:
    import scienceplots  # noqa: F401

    STYLE = ["science", "ieee", "no-latex", "grid"]
except ImportError:  # pragma: no cover - the locked environment includes SciencePlots
    STYLE = ["default"]

from ami.dataset import load_electricity_load_diagrams
from ami.publication_plotting import (
    build_attack_guard_matrix,
    build_system_tradeoff_rows,
    plot_attack_guard_matrix,
    plot_complete_issuance_ecdf,
    plot_release_path_ablation,
    plot_system_baseline_tradeoff,
)


PDF_EXPORT_STYLE = {"pdf.fonttype": 42, "ps.fonttype": 42}


def _save(fig: plt.Figure, output_dir: Path, stem: str) -> list[Path]:
    paths = [output_dir / f"{stem}.pdf", output_dir / f"{stem}.png"]
    with plt.rc_context(PDF_EXPORT_STYLE):
        for path in paths:
            fig.savefig(path, bbox_inches="tight", dpi=300)
    plt.close(fig)
    return paths


def compute_dr_case_profiles(
    dataset: str | Path,
    *,
    portfolio_size: int = 100,
    event_date: str = "2014-01-22",
    start_time: str = "17:00",
    end_time: str = "19:00",
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Build the eight-slot event profile and preceding-five-weekday baseline."""

    event_day = pd.Timestamp(event_date).normalize()
    month = event_day.to_period("M")
    frame = load_electricity_load_diagrams(
        dataset,
        start=str(month.start_time),
        end=str(month.end_time.floor("15min")),
    )
    if frame.shape[1] < portfolio_size:
        raise ValueError(
            f"portfolio requires {portfolio_size} active clients; dataset provides {frame.shape[1]}"
        )
    portfolio = frame.iloc[:, :portfolio_size]
    event_slots = pd.date_range(
        f"{event_date} {start_time}",
        f"{event_date} {end_time}",
        freq="15min",
        inclusive="left",
    )
    preceding_days = pd.bdate_range(end=event_day - pd.offsets.BDay(1), periods=5)
    if not event_slots.isin(portfolio.index).all():
        raise ValueError("event window is incomplete in the dataset")

    event_kw = portfolio.loc[event_slots].sum(axis=1).to_numpy(dtype=float)
    baseline_samples: list[np.ndarray] = []
    slot_offsets = event_slots - event_day
    for day in preceding_days:
        baseline_slots = pd.DatetimeIndex(day + slot_offsets)
        if not baseline_slots.isin(portfolio.index).all():
            raise ValueError(f"baseline day is incomplete in the dataset: {day.date()}")
        baseline_samples.append(
            portfolio.loc[baseline_slots].sum(axis=1).to_numpy(dtype=float)
        )
    baseline_kw = np.mean(np.vstack(baseline_samples), axis=0)
    profiles = pd.DataFrame(
        {
            "slot": event_slots.strftime("%H:%M"),
            "baseline_kw": baseline_kw,
            "event_kw": event_kw,
            "baseline_event_difference_kw": baseline_kw - event_kw,
        }
    )
    interval_hours = 0.25
    summary = {
        "baseline_energy_mwh": round(float(baseline_kw.sum() * interval_hours / 1000), 6),
        "event_energy_mwh": round(float(event_kw.sum() * interval_hours / 1000), 6),
        "baseline_event_difference_mwh": round(
            float((baseline_kw - event_kw).sum() * interval_hours / 1000), 6
        ),
    }
    return profiles, summary


def _write_complete_table(summary: pd.DataFrame, path: Path) -> None:
    lines = [
        r"\begin{tabular}{lrrrr}",
        r"\toprule",
        r"Path & Bits & P50 & P95 & P99 \\",
        r"\midrule",
    ]
    for strategy in ("ad-hoc", "periodic-accumulator"):
        for bits in (2048, 3072):
            row = summary[
                (summary["strategy"] == strategy)
                & (summary["paillier_bits"] == bits)
                & (summary["population"] == 10000)
            ].iloc[0]
            label = "Ad hoc" if strategy == "ad-hoc" else "Periodic"
            lines.append(
                f"{label} & {bits} & {row.p50_ms:.2f} & {row.p95_ms:.2f} & {row.p99_ms:.2f} \\\\"
            )
    lines.extend([r"\bottomrule", r"\end{tabular}"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_system_table(system: pd.DataFrame, path: Path) -> None:
    lines = [
        r"\begin{tabular}{lrrrrrr}",
        r"\toprule",
        r"Architecture & Paths & Storage & Release & Openings & States & Bounded item mode \\",
        r" & & (MB) & (MB) & exposed & & \\",
        r"\midrule",
    ]
    for row in system.itertuples(index=False):
        lines.append(
            f"{row.architecture} & {row.paths} & {row.storage_mb:.2f} & "
            f"{row.release_bytes / 1_000_000:.4f} & {row.component_openings_exposed:,} & "
            f"{row.state_domains:,} & {row.bounded_record_support} \\\\"
        )
    lines.extend([r"\bottomrule", r"\end{tabular}"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def generate_paper_artifacts(
    *,
    base_root: str | Path,
    complete_root: str | Path,
    system_baseline_csv: str | Path,
    output_dir: str | Path,
    dataset: str | Path | None = None,
) -> list[Path]:
    """Generate six result-derived figures and, when supplied, the UCI case figure."""

    base = Path(base_root)
    complete = Path(complete_root)
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    tables = target / "tables"
    derived_data = target / "data"
    tables.mkdir(exist_ok=True)
    derived_data.mkdir(exist_ok=True)

    raw = pd.read_csv(complete / "complete_issuance_raw.csv")
    summary = pd.read_csv(complete / "complete_issuance_summary.csv")
    core = pd.read_csv(base / "online_latency_summary.csv")
    lifecycle = pd.read_csv(base / "lifecycle_summary.csv")
    attacks = pd.read_csv(base / "attack_regressions.csv")
    system = pd.read_csv(system_baseline_csv)
    outputs: list[Path] = []

    with plt.style.context(STYLE):
        fig, ax = plt.subplots(figsize=(3.4, 2.55))
        markers = ["o", "s", "^", "D"]
        index = 0
        for bits in sorted(summary["paillier_bits"].unique()):
            for strategy in ("ad-hoc", "periodic-accumulator"):
                subset = summary[
                    (summary["paillier_bits"] == bits)
                    & (summary["strategy"] == strategy)
                ].sort_values("population")
                label = f"{bits}, {'ad hoc' if strategy == 'ad-hoc' else 'periodic'}"
                ax.plot(subset.population, subset.p50_ms, marker=markers[index], label=label + " P50")
                ax.plot(
                    subset.population,
                    subset.p95_ms,
                    marker=markers[index],
                    linestyle="--",
                    label=label + " P95",
                )
                index += 1
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("Meter population")
        ax.set_ylabel("Complete release latency (ms)")
        ax.legend(fontsize=5.3, ncol=2)
        outputs.extend(_save(fig, target, "fig_complete_issuance_scaling"))

        outputs.extend(
            _save(
                plot_complete_issuance_ecdf(raw),
                target,
                "fig_complete_issuance_ecdf",
            )
        )

        outputs.extend(
            _save(
                plot_release_path_ablation(summary, core),
                target,
                "fig_release_path_ablation",
            )
        )

        pivot = lifecycle.pivot_table(
            index="operation", columns="population", values="p95_ms", aggfunc="mean"
        )
        fig, ax = plt.subplots(figsize=(3.5, 2.55))
        image = ax.imshow(pivot.to_numpy(), aspect="auto", interpolation="nearest")
        ax.set_xticks(np.arange(len(pivot.columns)))
        ax.set_xticklabels([str(value) for value in pivot.columns], rotation=45)
        ax.set_yticks(np.arange(len(pivot.index)))
        ax.set_yticklabels([str(value).replace("_", " ") for value in pivot.index])
        ax.set_xlabel("Meter population")
        ax.set_title("P95 AMI lifecycle overhead (ms)")
        colorbar = fig.colorbar(image, ax=ax)
        colorbar.set_label("P95 latency (ms)")
        outputs.extend(_save(fig, target, "fig_lifecycle_heatmap"))

        outputs.extend(
            _save(
                plot_attack_guard_matrix(build_attack_guard_matrix(attacks)),
                target,
                "fig_attack_regression",
            )
        )

        outputs.extend(
            _save(
                plot_system_baseline_tradeoff(build_system_tradeoff_rows(system)),
                target,
                "fig_system_baseline_tradeoff",
            )
        )

        if dataset is not None:
            profiles, dr_summary = compute_dr_case_profiles(dataset)
            profiles.to_csv(derived_data / "dr_case_profile.csv", index=False)
            pd.DataFrame([dr_summary]).to_csv(derived_data / "dr_case_summary.csv", index=False)
            x = np.arange(len(profiles))
            fig, ax = plt.subplots(figsize=(5.8, 3.6))
            ax.plot(x, profiles["baseline_kw"], color="black", marker="o", label="Five-weekday baseline")
            ax.plot(x, profiles["event_kw"], color="red", marker="s", linestyle="--", label="Trace event window")
            ax.fill_between(x, profiles["event_kw"], profiles["baseline_kw"], color="0.75", label="Verified group response")
            ax.set_xticks(x)
            ax.set_xticklabels(profiles["slot"], rotation=35)
            ax.set_xlabel("15-min slot")
            ax.set_ylabel("Logical DR-group load (kW)")
            ax.set_title("Trace-driven DR verification workload")
            ax.legend()
            outputs.extend(_save(fig, target, "fig_dr_verification_case"))

            dr_table = [
                r"\begin{tabular}{lrr}",
                r"\toprule",
                r"Quantity & Plaintext & Encrypted recovery \\",
                r"\midrule",
                f"Baseline energy (MWh) & {dr_summary['baseline_energy_mwh']:.3f} & {dr_summary['baseline_energy_mwh']:.3f} \\\\",
                f"Event energy (MWh) & {dr_summary['event_energy_mwh']:.3f} & {dr_summary['event_energy_mwh']:.3f} \\\\",
                f"Baseline--event difference (MWh) & {dr_summary['baseline_event_difference_mwh']:.3f} & {dr_summary['baseline_event_difference_mwh']:.3f} \\\\",
                r"\bottomrule",
                r"\end{tabular}",
            ]
            (tables / "table_dr_case.tex").write_text("\n".join(dr_table) + "\n", encoding="utf-8")

    _write_complete_table(summary, tables / "table_complete_issuance_10k.tex")
    _write_system_table(system, tables / "table_system_baselines_10k.tex")
    return outputs


def main() -> int:
    repository_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-root", type=Path, default=repository_root / "results" / "reference_run")
    parser.add_argument(
        "--complete-root",
        type=Path,
        default=repository_root / "results" / "reference_run" / "expert_stage",
    )
    parser.add_argument(
        "--system-baseline",
        type=Path,
        default=repository_root / "paper_artifacts" / "data" / "system_baseline_10k.csv",
    )
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--output", type=Path, default=repository_root / "outputs" / "paper_artifacts")
    args = parser.parse_args()
    outputs = generate_paper_artifacts(
        base_root=args.base_root,
        complete_root=args.complete_root,
        system_baseline_csv=args.system_baseline,
        output_dir=args.output,
        dataset=args.dataset,
    )
    if args.dataset is None:
        print("generated six figures; provide --dataset to regenerate the UCI case figure")
    print(f"generated {len(outputs)} figure files under {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
