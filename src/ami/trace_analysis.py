"""Descriptive AMI trace analysis for smart-grid evaluation figures."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class TraceAnalysisResult:
    aggregate_timeseries: pd.DataFrame
    diurnal_profile: pd.DataFrame
    customer_statistics: pd.DataFrame
    load_shape_matrix: pd.DataFrame
    feeder_profile: pd.DataFrame


def analyze_trace(
    frame: pd.DataFrame,
    *,
    feeder_size: int = 50,
    top_clients: int = 40,
) -> TraceAnalysisResult:
    if frame.empty:
        raise ValueError("trace frame must not be empty")
    if feeder_size <= 0 or top_clients <= 0:
        raise ValueError("feeder_size and top_clients must be positive")

    aggregate_kw = frame.sum(axis=1)
    aggregate_timeseries = pd.DataFrame(
        {
            "timestamp": frame.index,
            "aggregate_kw": aggregate_kw.to_numpy(),
        }
    )

    diurnal_source = pd.DataFrame(
        {
            "aggregate_kw": aggregate_kw.to_numpy(),
            "hour": frame.index.hour,
            "day_type": np.where(frame.index.dayofweek >= 5, "weekend", "weekday"),
        }
    )
    diurnal_profile = (
        diurnal_source.groupby(["day_type", "hour"], dropna=False)["aggregate_kw"]
        .agg(mean_kw="mean", p05_kw=lambda s: s.quantile(0.05), p95_kw=lambda s: s.quantile(0.95))
        .reset_index()
    )

    slot_energy = frame * 0.25
    daily_energy = slot_energy.resample("1D").sum(min_count=1)
    mean_kw = frame.mean(axis=0)
    peak_kw = frame.max(axis=0)
    par = peak_kw / mean_kw.replace(0, np.nan)
    customer_statistics = pd.DataFrame(
        {
            "client_id": frame.columns.astype(str),
            "mean_kw": mean_kw.to_numpy(),
            "peak_kw": peak_kw.to_numpy(),
            "peak_to_average_ratio": par.to_numpy(),
            "mean_daily_kwh": daily_energy.mean(axis=0).to_numpy(),
            "monthly_kwh": slot_energy.sum(axis=0).to_numpy(),
        }
    )

    selected_clients = (
        customer_statistics.sort_values("monthly_kwh", ascending=False)
        .head(min(top_clients, len(customer_statistics)))["client_id"]
        .tolist()
    )
    hourly_client = frame[selected_clients].groupby(frame.index.hour).mean().T
    normalized = hourly_client.div(hourly_client.max(axis=1).replace(0, np.nan), axis=0).fillna(0)
    load_shape_matrix = normalized.reset_index().rename(columns={"index": "client_id"})
    load_shape_matrix.columns = ["client_id"] + [f"hour_{int(value):02d}" for value in normalized.columns]

    clients = list(frame.columns)
    feeder_rows: list[dict[str, object]] = []
    for start in range(0, len(clients), feeder_size):
        feeder = f"F{start // feeder_size + 1:03d}"
        columns = clients[start : start + feeder_size]
        feeder_series = frame[columns].sum(axis=1)
        hourly = feeder_series.groupby(frame.index.hour).mean()
        for hour, value in hourly.items():
            feeder_rows.append(
                {
                    "feeder": feeder,
                    "hour": int(hour),
                    "mean_kw": float(value),
                    "meter_count": len(columns),
                }
            )

    return TraceAnalysisResult(
        aggregate_timeseries=aggregate_timeseries,
        diurnal_profile=diurnal_profile,
        customer_statistics=customer_statistics,
        load_shape_matrix=load_shape_matrix,
        feeder_profile=pd.DataFrame(feeder_rows),
    )
