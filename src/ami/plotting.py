"""Generate AMI evaluation figures exclusively from archived CSV files."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
try:
    import scienceplots  # noqa: F401
    plt.style.use(["science", "ieee", "no-latex", "grid"])
except ImportError:
    plt.style.use("default")


def _save(fig, base: Path) -> list[Path]:
    paths = [base.with_suffix(".pdf"), base.with_suffix(".png")]
    for path in paths:
        fig.savefig(path, bbox_inches="tight", dpi=300)
    plt.close(fig)
    return paths


def generate_ami_figures(input_dir: str | Path, output_dir: str | Path) -> list[Path]:
    source = Path(input_dir)
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []

    latency = pd.read_csv(source / "ami_latency_summary.csv")
    query = latency[latency["operation"] == "end_to_end_query"].copy()
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    grouping = [column for column in ("paillier_bits", "window") if column in query]
    grouped = query.groupby(grouping, dropna=False) if grouping else [((), query)]
    for key, group in grouped:
        key_tuple = key if isinstance(key, tuple) else (key,)
        label_parts = [f"{name}={value}" for name, value in zip(grouping, key_tuple)]
        label_prefix = ", ".join(label_parts) or "query"
        ordered = group.sort_values("population")
        ax.plot(ordered["population"], ordered["p50_ms"], marker="o", label=f"{label_prefix}, P50")
        ax.plot(ordered["population"], ordered["p95_ms"], marker="s", linestyle="--", label=f"{label_prefix}, P95")
    ax.set_xlabel("Meter population")
    ax.set_ylabel("Latency (ms)")
    ax.set_title("AMI end-to-end aggregate query latency")
    ax.grid(True, alpha=0.25)
    ax.legend(fontsize=7)
    outputs.extend(_save(fig, target / "fig_ami_end_to_end_latency"))

    mode = pd.read_csv(source / "ami_release_mode_comparison.csv")
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    grouping = [column for column in ("paillier_bits", "threshold", "mode") if column in mode]
    for key, group in mode.groupby(grouping, dropna=False):
        key_tuple = key if isinstance(key, tuple) else (key,)
        label = ", ".join(f"{name}={value}" for name, value in zip(grouping, key_tuple))
        ordered = group.sort_values("population")
        ax.plot(ordered["population"], ordered["release_bytes"], marker="o", label=label)
    ax.set_xlabel("Meter population")
    ax.set_ylabel("Release communication (bytes)")
    ax.set_yscale("log")
    ax.set_title("Item-level versus aggregate-only release communication")
    ax.grid(True, alpha=0.25)
    ax.legend(fontsize=6)
    outputs.extend(_save(fig, target / "fig_ami_release_communication"))

    lifecycle = pd.read_csv(source / "lifecycle" / "ami_latency_summary.csv")
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    for operation, group in lifecycle.groupby("operation"):
        ordered = group.sort_values("population")
        ax.plot(ordered["population"], ordered["p95_ms"], marker="o", label=operation)
    ax.set_xlabel("Meter population")
    ax.set_ylabel("P95 latency (ms)")
    ax.set_title("AMI membership and epoch lifecycle overhead")
    ax.grid(True, alpha=0.25)
    ax.legend(fontsize=7)
    outputs.extend(_save(fig, target / "fig_ami_lifecycle_p95"))

    return outputs
