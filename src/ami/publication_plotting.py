"""SciencePlots-based figures for the TSG AMI evaluation."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter
import numpy as np
import pandas as pd
import scienceplots  # noqa: F401 - registers styles


_STYLE = ["science", "ieee", "no-latex", "grid"]

SYSTEM_ARCHITECTURE_ORDER = (
    "Fixed aggregate",
    "Per-meter then sum",
    "Dual path",
    "Proposed",
)
SYSTEM_INPUT_COLUMNS = (
    "architecture",
    "paths",
    "storage_mb",
    "release_bytes",
    "component_openings_exposed",
    "state_domains",
    "bounded_record_support",
)
ATTACK_ORDER = (
    "cross-meter",
    "cross-feeder",
    "cross-window",
    "cross-purpose",
    "item-to-aggregate",
    "aggregate-to-item",
    "aggregate-set-substitution",
    "stale-epoch-replay",
)
ATTACK_GUARD_ORDER = (
    "Context binding",
    "Mode binding",
    "Set integrity",
    "Epoch freshness",
)
_ATTACK_FIRST_GUARD = {
    "cross-meter": "Context binding",
    "cross-feeder": "Context binding",
    "cross-window": "Context binding",
    "cross-purpose": "Context binding",
    "item-to-aggregate": "Mode binding",
    "aggregate-to-item": "Mode binding",
    "aggregate-set-substitution": "Set integrity",
    "stale-epoch-replay": "Epoch freshness",
}
_ATTACK_DISPLAY_LABEL = {
    "cross-meter": "Cross-meter",
    "cross-feeder": "Cross-feeder",
    "cross-window": "Cross-window",
    "cross-purpose": "Cross-purpose",
    "item-to-aggregate": "Item-to-aggregate",
    "aggregate-to-item": "Aggregate-to-item",
    "aggregate-set-substitution": "Set substitution",
    "stale-epoch-replay": "Stale-epoch replay",
}
_PRIMARY_BLUE = "#1F5A91"
_PRIMARY_EDGE = "#123B5D"
_NEUTRAL_MARK = "#747B84"
_NEUTRAL_EDGE = "#3F454D"
_EXPORT_STYLE = {"pdf.fonttype": 42, "ps.fonttype": 42}
_ARCHIVED_FIGURE_STYLE = {
    "font.family": "serif",
    "font.size": 8,
    "axes.titlesize": 8,
    "axes.labelsize": 8,
    "legend.fontsize": 6,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "lines.linewidth": 1.0,
    "lines.markersize": 3.5,
}


def _strict_boolean(series: pd.Series, *, field: str) -> pd.Series:
    if pd.api.types.is_bool_dtype(series.dtype):
        return series.astype(bool)
    normalized = series.astype(str).str.strip().str.lower()
    values = normalized.map({"true": True, "false": False, "yes": True, "no": False})
    if values.isna().any():
        invalid = sorted(set(series[values.isna()].astype(str)))
        raise ValueError(f"{field} contains non-boolean values: {invalid}")
    return values.astype(bool)


def build_system_tradeoff_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Validate and normalize the four architecture-accounting rows."""
    if tuple(frame.columns) != SYSTEM_INPUT_COLUMNS:
        raise ValueError(
            "system tradeoff columns must be exactly "
            f"{list(SYSTEM_INPUT_COLUMNS)}"
        )
    if frame["architecture"].duplicated().any():
        raise ValueError("system tradeoff architectures must be unique")
    if set(frame["architecture"]) != set(SYSTEM_ARCHITECTURE_ORDER):
        raise ValueError(
            "system tradeoff rows must contain exactly "
            f"{list(SYSTEM_ARCHITECTURE_ORDER)}"
        )

    rows = frame.copy()
    numeric = (
        "paths",
        "storage_mb",
        "release_bytes",
        "component_openings_exposed",
        "state_domains",
    )
    for column in numeric:
        rows[column] = pd.to_numeric(rows[column], errors="raise")
        if not np.isfinite(rows[column].to_numpy(dtype=float)).all():
            raise ValueError(f"{column} must contain finite values")
    if (rows[["paths", "storage_mb", "release_bytes", "state_domains"]] <= 0).any().any():
        raise ValueError("paths, storage, release, and states must be positive")
    if (rows["component_openings_exposed"] < 0).any():
        raise ValueError("component openings must be non-negative")

    rows["bounded_record_support"] = _strict_boolean(
        rows["bounded_record_support"], field="bounded_record_support"
    )
    rows = rows.set_index("architecture").loc[list(SYSTEM_ARCHITECTURE_ORDER)].reset_index()
    return pd.DataFrame(
        {
            "architecture": rows["architecture"],
            "paths": rows["paths"],
            "storage_mb": rows["storage_mb"],
            "release_mb": rows["release_bytes"] / 1_000_000,
            "openings_exposed": rows["component_openings_exposed"],
            "states": rows["state_domains"],
            "bounded_item_mode": rows["bounded_record_support"],
        }
    )


def build_attack_guard_matrix(frame: pd.DataFrame) -> pd.DataFrame:
    """Map each archived misuse case to the first rejecting guard."""
    required = {"attack", "rejected"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"attack regressions missing columns: {sorted(missing)}")
    if frame["attack"].duplicated().any():
        raise ValueError("attack identifiers must be unique")
    if set(frame["attack"]) != set(ATTACK_ORDER):
        raise ValueError(f"attack regressions must contain exactly {list(ATTACK_ORDER)}")
    if not _strict_boolean(frame["rejected"], field="rejected").all():
        raise ValueError("all attack cases must be rejected")

    matrix = pd.DataFrame(0, index=ATTACK_ORDER, columns=ATTACK_GUARD_ORDER, dtype=int)
    for attack, guard in _ATTACK_FIRST_GUARD.items():
        matrix.loc[attack, guard] = 1
    return matrix


def plot_system_baseline_tradeoff(rows: pd.DataFrame) -> plt.Figure:
    """Plot the four modeled architectures in storage--release space."""
    expected = (
        "architecture",
        "paths",
        "storage_mb",
        "release_mb",
        "openings_exposed",
        "states",
        "bounded_item_mode",
    )
    if tuple(rows.columns) != expected:
        raise ValueError(f"normalized system rows must have columns {list(expected)}")

    with plt.style.context("default"), plt.rc_context(_ARCHIVED_FIGURE_STYLE):
        figure, axis = plt.subplots(figsize=(3.25, 2.55))
        label_layout = {
            "Fixed aggregate": (5, 8, "left"),
            "Per-meter then sum": (0, -25, "center"),
            "Dual path": (-5, 8, "right"),
            "Proposed": (-5, 8, "right"),
        }
        for row in rows.itertuples(index=False):
            bounded = bool(row.bounded_item_mode)
            proposed = row.architecture == "Proposed"
            mark = axis.scatter(
                [row.storage_mb],
                [row.release_mb],
                s=58 if proposed else 43,
                marker="o" if bounded else "X",
                facecolor=_PRIMARY_BLUE if proposed else _NEUTRAL_MARK,
                edgecolor=_PRIMARY_EDGE if proposed else _NEUTRAL_EDGE,
                linewidth=0.8,
                zorder=4 if proposed else 3,
            )
            mark.set_gid(
                f"architecture:{row.architecture}:bounded:{'yes' if bounded else 'no'}"
            )
            dx, dy, alignment = label_layout[row.architecture]
            axis.annotate(
                f"{row.architecture}\n{int(row.openings_exposed):,} openings",
                xy=(row.storage_mb, row.release_mb),
                xytext=(dx, dy),
                textcoords="offset points",
                ha=alignment,
                va="bottom" if dy >= 0 else "top",
                fontsize=5.8,
                fontweight="bold" if proposed else "normal",
                color=_PRIMARY_EDGE if proposed else _NEUTRAL_EDGE,
            )

        axis.set_yscale("log")
        axis.set_xlim(3.5, 25.5)
        axis.set_ylim(0.00065, 35)
        axis.set_xticks([5, 10, 15, 20, 25])
        axis.set_yticks([0.001, 0.01, 0.1, 1, 10])
        axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _position: f"{value:g}"))
        axis.set_xlabel("Modeled storage (MB)")
        axis.set_ylabel("Modeled release communication (MB)")
        axis.set_title("AMI architecture tradeoff at 10,000 meters")
        axis.grid(True, which="major", color="#D4D7DB", linewidth=0.45, alpha=0.8)
        axis.grid(False, which="minor")
        axis.legend(
            handles=[
                Line2D(
                    [0],
                    [0],
                    marker="o",
                    linestyle="none",
                    markerfacecolor=_NEUTRAL_MARK,
                    markeredgecolor=_NEUTRAL_EDGE,
                    markersize=4.5,
                    label="Yes",
                ),
                Line2D(
                    [0],
                    [0],
                    marker="X",
                    linestyle="none",
                    color=_NEUTRAL_MARK,
                    markeredgecolor=_NEUTRAL_EDGE,
                    markersize=4.5,
                    label="No",
                ),
            ],
            title="Bounded item mode",
            loc="upper left",
            fontsize=5.5,
            title_fontsize=5.7,
            frameon=True,
            borderpad=0.35,
            handletextpad=0.35,
            labelspacing=0.25,
        )
        figure.subplots_adjust(left=0.19, right=0.98, bottom=0.20, top=0.86)
    return figure


def plot_attack_guard_matrix(matrix: pd.DataFrame) -> plt.Figure:
    """Plot the first rejecting guard for each constructed misuse case."""
    if tuple(matrix.index) != ATTACK_ORDER or tuple(matrix.columns) != ATTACK_GUARD_ORDER:
        raise ValueError("attack guard matrix has unexpected row or column order")
    values = matrix.to_numpy(dtype=int)
    if not np.isin(values, [0, 1]).all() or not np.all(values.sum(axis=1) == 1):
        raise ValueError("attack guard matrix must have one active guard per attack")

    with plt.style.context("default"), plt.rc_context(_ARCHIVED_FIGURE_STYLE):
        figure, axis = plt.subplots(figsize=(3.8, 2.55))
        y_positions = np.arange(len(ATTACK_ORDER))
        marks = axis.scatter(
            values.argmax(axis=1),
            y_positions,
            marker="s",
            s=66,
            facecolor=_PRIMARY_BLUE,
            edgecolor=_PRIMARY_EDGE,
            linewidth=0.7,
            zorder=3,
        )
        marks.set_gid("first-rejecting-guards")

        axis.set_xlim(-0.5, len(ATTACK_GUARD_ORDER) - 0.5)
        axis.set_ylim(-0.5, len(ATTACK_ORDER) - 0.5)
        axis.invert_yaxis()
        axis.set_xticks(np.arange(len(ATTACK_GUARD_ORDER)))
        axis.set_xticklabels([label.replace(" ", "\n") for label in ATTACK_GUARD_ORDER])
        axis.set_yticks(y_positions)
        axis.set_yticklabels([_ATTACK_DISPLAY_LABEL[attack] for attack in ATTACK_ORDER])
        axis.set_xticks(np.arange(-0.5, len(ATTACK_GUARD_ORDER), 1), minor=True)
        axis.set_yticks(np.arange(-0.5, len(ATTACK_ORDER), 1), minor=True)
        axis.grid(False, which="major")
        axis.grid(True, which="minor", color="#D4D7DB", linewidth=0.45)
        axis.tick_params(which="minor", bottom=False, left=False)
        axis.tick_params(axis="x", labelsize=6.1, pad=3)
        axis.tick_params(axis="y", labelsize=6.2, pad=2)
        axis.set_title("First rejecting guard by misuse case")
        for spine in axis.spines.values():
            spine.set_color("#AEB3B9")
            spine.set_linewidth(0.55)
        figure.subplots_adjust(left=0.34, right=0.985, bottom=0.22, top=0.87)
    return figure


def plot_complete_issuance_ecdf(raw: pd.DataFrame) -> plt.Figure:
    """Plot complete-release latency at the largest archived population."""
    with plt.style.context("default"), plt.rc_context(_ARCHIVED_FIGURE_STYLE):
        figure, axis = plt.subplots(figsize=(3.25, 2.45))
        max_population = int(raw["population"].max())
        for bits in sorted(raw["paillier_bits"].unique()):
            for strategy, linestyle in (
                ("ad-hoc", "-"),
                ("periodic-accumulator", "--"),
            ):
                values = np.sort(
                    raw[
                        (raw["paillier_bits"] == bits)
                        & (raw["population"] == max_population)
                        & (raw["strategy"] == strategy)
                    ]["total_ms"].to_numpy()
                )
                if not len(values):
                    continue
                probabilities = np.arange(1, len(values) + 1) / len(values)
                axis.step(
                    values,
                    probabilities,
                    where="post",
                    linestyle=linestyle,
                    label=f"{bits}, {'ad hoc' if strategy == 'ad-hoc' else 'periodic'}",
                )
        axis.set_xscale("log")
        axis.set_xlabel("Complete release latency (ms)")
        axis.set_ylabel("Empirical CDF")
        axis.legend(fontsize=6, loc="upper center")
    return figure


def plot_release_path_ablation(
    summary: pd.DataFrame, core: pd.DataFrame
) -> plt.Figure:
    """Compare aggregation core, ad-hoc, and periodic release paths."""
    populations = (50, 1000, 10000)
    core_queries = core[core["operation"] == "online_aggregate_query"].copy()
    with plt.style.context("default"), plt.rc_context(_ARCHIVED_FIGURE_STYLE):
        figure, axis = plt.subplots(figsize=(3.25, 2.45))
        markers = ("o", "s", "^", "D")
        for bits, marker in zip(sorted(summary["paillier_bits"].unique()), markers):
            core_subset = core_queries[
                (core_queries["paillier_bits"] == bits)
                & (core_queries["population"].isin(populations))
            ].sort_values("population")
            ad_hoc = summary[
                (summary["paillier_bits"] == bits)
                & (summary["strategy"] == "ad-hoc")
                & (summary["population"].isin(populations))
            ].sort_values("population")
            periodic = summary[
                (summary["paillier_bits"] == bits)
                & (summary["strategy"] == "periodic-accumulator")
                & (summary["population"].isin(populations))
            ].sort_values("population")
            if not core_subset.empty:
                axis.plot(
                    core_subset.population,
                    core_subset.p50_ms.round(2),
                    marker=marker,
                    label=f"{bits} aggregation core",
                )
            if not ad_hoc.empty:
                axis.plot(
                    ad_hoc.population,
                    ad_hoc.p50_ms.round(2),
                    marker=marker,
                    linestyle="--",
                    label=f"{bits} complete ad hoc",
                )
            if not periodic.empty:
                axis.plot(
                    periodic.population,
                    periodic.p50_ms.round(2),
                    marker=marker,
                    linestyle=":",
                    label=f"{bits} periodic release",
                )
        axis.set_xscale("log")
        axis.set_yscale("log")
        axis.set_xlabel("Meter population")
        axis.set_ylabel("P50 latency (ms)")
        axis.legend(fontsize=5.3, ncol=1, loc="upper left")
    return figure


def _save(fig: plt.Figure, base: Path) -> list[Path]:
    outputs = [base.with_suffix(".pdf"), base.with_suffix(".png")]
    with plt.rc_context(_EXPORT_STYLE):
        for path in outputs:
            fig.savefig(path, bbox_inches="tight", dpi=300)
    plt.close(fig)
    return outputs


def _quantile_summary(frame: pd.DataFrame) -> pd.DataFrame:
    grouping = ["paillier_bits", "population", "operation"]
    return (
        frame.groupby(grouping, dropna=False)["latency_ms"]
        .agg(
            p50_ms=lambda s: s.quantile(0.50),
            p95_ms=lambda s: s.quantile(0.95),
            p99_ms=lambda s: s.quantile(0.99),
            mean_ms="mean",
        )
        .reset_index()
    )


def generate_publication_figures(
    input_dir: str | Path, output_dir: str | Path
) -> list[Path]:
    source = Path(input_dir)
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []

    with plt.style.context(_STYLE):
        descriptive_inputs = [
            source / "aggregate_timeseries.csv",
            source / "diurnal_profile.csv",
            source / "customer_statistics.csv",
            source / "load_shape_matrix.csv",
            source / "feeder_profile.csv",
        ]
        if all(path.exists() for path in descriptive_inputs):
            # Dataset-level operational characterization from the real UCI trace.
            aggregate_ts = pd.read_csv(source / "aggregate_timeseries.csv", parse_dates=["timestamp"])
            aggregate_ts["date"] = aggregate_ts["timestamp"].dt.floor("D")
            daily = aggregate_ts.groupby("date")["aggregate_kw"].agg(mean_kw="mean", peak_kw="max").reset_index()
            fig, ax = plt.subplots(figsize=(3.5, 2.45))
            ax.plot(daily["date"], daily["mean_kw"], marker="o", label="daily mean")
            ax.plot(daily["date"], daily["peak_kw"], marker="s", linestyle="--", label="daily peak")
            ax.set_xlabel("Day in January 2014")
            ax.set_ylabel("Aggregate load (kW)")
            ax.set_title("Observed AMI aggregate-load variation")
            ax.legend(fontsize=6.5)
            fig.autofmt_xdate()
            outputs.extend(_save(fig, target / "fig_observed_daily_load"))

            diurnal = pd.read_csv(source / "diurnal_profile.csv")
            fig, ax = plt.subplots(figsize=(3.5, 2.45))
            for day_type, group in diurnal.groupby("day_type"):
                ordered = group.sort_values("hour")
                ax.plot(ordered["hour"], ordered["mean_kw"], marker="o", label=day_type)
                ax.fill_between(ordered["hour"], ordered["p05_kw"], ordered["p95_kw"], alpha=0.15)
            ax.set_xlabel("Hour of day")
            ax.set_ylabel("Aggregate load (kW)")
            ax.set_title("Weekday/weekend diurnal profile with P05--P95 band")
            ax.legend(fontsize=7)
            outputs.extend(_save(fig, target / "fig_diurnal_profile"))

            customer = pd.read_csv(source / "customer_statistics.csv")
            fig, ax = plt.subplots(figsize=(3.5, 2.45))
            values = np.sort(customer["mean_daily_kwh"].to_numpy())
            probabilities = np.arange(1, len(values) + 1) / len(values)
            ax.plot(values, probabilities)
            ax.set_xscale("log")
            ax.set_xlabel("Mean daily energy per customer (kWh)")
            ax.set_ylabel("Empirical CDF")
            ax.set_title("Customer-energy heterogeneity")
            outputs.extend(_save(fig, target / "fig_customer_energy_ecdf"))

            fig, ax = plt.subplots(figsize=(3.5, 2.45))
            par = customer["peak_to_average_ratio"].replace([np.inf, -np.inf], np.nan).dropna()
            ax.boxplot([par.to_numpy()], tick_labels=["active customers"], showmeans=True, showfliers=False)
            ax.set_ylabel("Peak-to-average ratio")
            ax.set_title("Customer load-volatility distribution")
            outputs.extend(_save(fig, target / "fig_customer_par_boxplot"))

            load_shapes = pd.read_csv(source / "load_shape_matrix.csv")
            matrix = load_shapes.drop(columns=["client_id"]).to_numpy()
            fig, ax = plt.subplots(figsize=(3.5, 2.75))
            image = ax.imshow(matrix, aspect="auto", interpolation="nearest")
            ax.set_xlabel("Hour of day")
            ax.set_ylabel("Top customers by monthly energy")
            ax.set_xticks(np.arange(0, 24, 3))
            ax.set_xticklabels([str(value) for value in range(0, 24, 3)])
            ax.set_title("Normalized customer load-shape diversity")
            colorbar = fig.colorbar(image, ax=ax)
            colorbar.set_label("Normalized load")
            outputs.extend(_save(fig, target / "fig_load_shape_heatmap"))

            feeder = pd.read_csv(source / "feeder_profile.csv")
            fig, ax = plt.subplots(figsize=(3.5, 2.45))
            for feeder_id, group in feeder.groupby("feeder"):
                if int(str(feeder_id).lstrip("F")) > 5:
                    continue
                ordered = group.sort_values("hour")
                ax.plot(ordered["hour"], ordered["mean_kw"], marker="o", label=feeder_id)
            ax.set_xlabel("Hour of day")
            ax.set_ylabel("Mean feeder load (kW)")
            ax.set_title("Representative feeder-level load profiles")
            ax.legend(fontsize=6, ncols=2)
            outputs.extend(_save(fig, target / "fig_feeder_profiles"))

        trace = pd.read_csv(source / "trace_statistics.csv")
        for unit, unit_frame in trace.groupby("unit"):
            fig, ax = plt.subplots(figsize=(3.5, 2.45))
            for window, group in unit_frame.groupby("window"):
                ordered = group.sort_values("population")
                ax.plot(
                    ordered["population"],
                    ordered["p95_value"],
                    marker="o",
                    label=f"{window} P95",
                )
                ax.plot(
                    ordered["population"],
                    ordered["peak_value"],
                    marker="s",
                    linestyle="--",
                    label=f"{window} peak",
                )
            ax.set_xscale("log")
            ax.set_xlabel("Meter population")
            ax.set_ylabel(f"Aggregate load ({unit})")
            ax.set_title(f"Trace-driven {unit} workload scaling")
            ax.legend(fontsize=6)
            outputs.extend(
                _save(fig, target / f"fig_trace_scaling_{unit.lower()}")
            )

        ingestion = pd.read_csv(source / "ingestion_latency.csv")
        fig, ax = plt.subplots(figsize=(3.5, 2.55))
        labels: list[str] = []
        samples: list[np.ndarray] = []
        for (bits, window), group in ingestion.groupby(
            ["paillier_bits", "window"], dropna=False
        ):
            labels.append(f"{bits}\n{window}")
            samples.append(group["latency_ms"].to_numpy())
        ax.boxplot(samples, tick_labels=labels, showmeans=True, showfliers=False)
        ax.set_ylabel("ProtectReading latency (ms)")
        ax.set_title("Real-trace ingestion latency distribution")
        outputs.extend(_save(fig, target / "fig_ingestion_boxplot"))

        online = pd.read_csv(source / "online_latency.csv")
        summary = _quantile_summary(online)
        query = summary[summary["operation"] == "online_aggregate_query"]
        fig, ax = plt.subplots(figsize=(3.5, 2.55))
        for bits, group in query.groupby("paillier_bits"):
            ordered = group.sort_values("population")
            ax.plot(
                ordered["population"], ordered["p50_ms"], marker="o", label=f"{bits} P50"
            )
            ax.plot(
                ordered["population"],
                ordered["p95_ms"],
                marker="s",
                linestyle="--",
                label=f"{bits} P95",
            )
            ax.plot(
                ordered["population"],
                ordered["p99_ms"],
                marker="^",
                linestyle=":",
                label=f"{bits} P99",
            )
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("Meter population")
        ax.set_ylabel("Online aggregate-query latency (ms)")
        ax.set_title("Tail latency under encrypted AMI scaling")
        ax.legend(fontsize=5.5, ncols=2)
        outputs.extend(_save(fig, target / "fig_online_query_tail_latency"))

        # Per-meter cost and empirical linear scaling reveal fixed opening cost vs.
        # population-dependent aggregation cost.
        fig, ax = plt.subplots(figsize=(3.5, 2.55))
        for bits, group in query.groupby("paillier_bits"):
            ordered = group.sort_values("population")
            ax.plot(
                ordered["population"],
                ordered["p50_ms"] / ordered["population"],
                marker="o",
                label=f"{bits}-bit",
            )
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("Meter population")
        ax.set_ylabel("P50 latency per meter (ms)")
        ax.set_title("Amortized encrypted-query cost")
        ax.legend(fontsize=7)
        outputs.extend(_save(fig, target / "fig_online_amortized_cost"))

        tail = query.copy()
        tail["tail_inflation"] = tail["p99_ms"] / tail["p50_ms"]
        pivot = tail.pivot(index="paillier_bits", columns="population", values="tail_inflation")
        fig, ax = plt.subplots(figsize=(3.5, 2.25))
        image = ax.imshow(pivot.to_numpy(), aspect="auto", interpolation="nearest")
        ax.set_xticks(np.arange(len(pivot.columns)))
        ax.set_xticklabels([str(value) for value in pivot.columns], rotation=45)
        ax.set_yticks(np.arange(len(pivot.index)))
        ax.set_yticklabels([str(value) for value in pivot.index])
        ax.set_xlabel("Meter population")
        ax.set_ylabel("Paillier bits")
        ax.set_title("P99/P50 tail-inflation ratio")
        colorbar = fig.colorbar(image, ax=ax)
        colorbar.set_label("P99 / P50")
        outputs.extend(_save(fig, target / "fig_tail_inflation_heatmap"))

        fig, ax = plt.subplots(figsize=(3.5, 2.55))
        max_population = online["population"].max()
        cdf_data = online[
            (online["population"] == max_population)
            & (online["operation"] == "online_aggregate_query")
        ]
        for bits, group in cdf_data.groupby("paillier_bits"):
            values = np.sort(group["latency_ms"].to_numpy())
            probabilities = np.arange(1, len(values) + 1) / len(values)
            ax.plot(values, probabilities, label=f"{bits}-bit")
        ax.set_xlabel("Latency (ms)")
        ax.set_ylabel("Empirical CDF")
        ax.set_title(f"Online latency distribution at {max_population:,} meters")
        ax.legend(fontsize=7)
        outputs.extend(_save(fig, target / "fig_online_latency_ecdf"))

        components = summary[
            summary["operation"].isin(
                ["ciphertext_aggregate", "randomness_aggregate", "aggregate_open"]
            )
        ]
        selected_pops = sorted(components["population"].unique())
        if len(selected_pops) > 3:
            selected_pops = [selected_pops[0], selected_pops[len(selected_pops)//2], selected_pops[-1]]
        selected = components[components["population"].isin(selected_pops)]
        fig, ax = plt.subplots(figsize=(3.5, 2.65))
        categories = []
        bottoms = None
        x = np.arange(len(selected_pops) * selected["paillier_bits"].nunique())
        pairs = [
            (bits, pop)
            for bits in sorted(selected["paillier_bits"].unique())
            for pop in selected_pops
        ]
        bottoms = np.zeros(len(pairs))
        for operation in ["ciphertext_aggregate", "randomness_aggregate", "aggregate_open"]:
            values = []
            for bits, pop in pairs:
                row = selected[
                    (selected["paillier_bits"] == bits)
                    & (selected["population"] == pop)
                    & (selected["operation"] == operation)
                ]
                values.append(float(row["p50_ms"].iloc[0]) if not row.empty else 0.0)
            ax.bar(x, values, bottom=bottoms, label=operation.replace("_", " "))
            bottoms += np.asarray(values)
        ax.set_xticks(x)
        ax.set_xticklabels([f"{bits}\n{pop}" for bits, pop in pairs])
        ax.set_ylabel("P50 latency (ms)")
        ax.set_xlabel("Paillier bits / meter population")
        ax.set_title("Online aggregate-query latency composition")
        ax.legend(fontsize=5.5)
        outputs.extend(_save(fig, target / "fig_online_latency_composition"))

        mode = pd.read_csv(source / "release_mode_comparison.csv")
        fig, ax = plt.subplots(figsize=(3.5, 2.55))
        grouping = [column for column in ["paillier_bits", "threshold", "mode"] if column in mode]
        for key, group in mode.groupby(grouping, dropna=False):
            key_tuple = key if isinstance(key, tuple) else (key,)
            label = ", ".join(str(value) for value in key_tuple)
            ordered = group.sort_values("population")
            ax.plot(ordered["population"], ordered["release_bytes"], marker="o", label=label)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("Meter population")
        ax.set_ylabel("Release communication (bytes)")
        ax.set_title("Item-level vs. aggregate-only communication")
        ax.legend(fontsize=5.2)
        outputs.extend(_save(fig, target / "fig_release_communication"))

        if "disclosed_item_openings" in mode.columns:
            fig, ax = plt.subplots(figsize=(3.5, 2.55))
            for release_mode, group in mode.groupby("mode"):
                ax.scatter(
                    group["release_bytes"],
                    group["disclosed_item_openings"],
                    label=release_mode,
                    alpha=0.75,
                )
            ax.set_xscale("log")
            positive = mode["disclosed_item_openings"] > 0
            if positive.any():
                ax.set_yscale("symlog", linthresh=1)
            ax.set_xlabel("Release communication (bytes)")
            ax.set_ylabel("Disclosed item openings")
            ax.set_title("Communication-privacy exposure frontier")
            ax.legend(fontsize=6)
            outputs.extend(_save(fig, target / "fig_exposure_communication_frontier"))

        system_path = source / "system_baseline_tradeoff.csv"
        if system_path.exists():
            system_rows = build_system_tradeoff_rows(pd.read_csv(system_path))
            outputs.extend(
                _save(
                    plot_system_baseline_tradeoff(system_rows),
                    target / "fig_system_baseline_tradeoff",
                )
            )

        lifecycle = pd.read_csv(source / "lifecycle_summary.csv")
        if {"operation", "population", "p95_ms"}.issubset(lifecycle.columns):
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
            outputs.extend(_save(fig, target / "fig_lifecycle_heatmap"))

        attack_matrix = build_attack_guard_matrix(
            pd.read_csv(source / "attack_regressions.csv")
        )
        outputs.extend(
            _save(
                plot_attack_guard_matrix(attack_matrix),
                target / "fig_attack_regression",
            )
        )

    return outputs
