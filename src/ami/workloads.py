"""Deterministic feeder populations and operational query windows."""

from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd


def _stable_unit_interval(seed: int, virtual_index: int, label: str) -> float:
    digest = hashlib.sha256(f"{seed}|{virtual_index}|{label}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / (2**64 - 1)


def build_virtual_population(
    observed: pd.DataFrame,
    target_meters: int,
    *,
    seed: int = 2026,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build a deterministic trace-driven population from observed profiles.

    The first min(target, observed) profiles are untouched.  Additional virtual
    meters reuse an observed profile with a deterministic day shift and a
    multiplicative factor in [0.8, 1.2].  The mapping is emitted explicitly so
    no virtual meter can be misreported as an independently observed client.
    """

    if observed.empty or observed.shape[1] == 0:
        raise ValueError("observed population must not be empty")
    if target_meters <= 0:
        raise ValueError("target_meters must be positive")
    base_columns = list(observed.columns)
    rows_per_day = 96
    result: dict[str, np.ndarray] = {}
    mapping: list[dict[str, object]] = []

    for index in range(target_meters):
        source_index = index % len(base_columns)
        source_meter = str(base_columns[source_index])
        output_meter = f"M{index + 1:05d}"
        is_virtual = index >= len(base_columns)
        if is_virtual:
            scale = 0.8 + 0.4 * _stable_unit_interval(seed, index, "scale")
            available_days = max(1, len(observed) // rows_per_day)
            day_shift = int(_stable_unit_interval(seed, index, "shift") * available_days)
            shifted = np.roll(observed.iloc[:, source_index].to_numpy(), day_shift * rows_per_day)
            values = shifted * scale
        else:
            scale = 1.0
            day_shift = 0
            values = observed.iloc[:, source_index].to_numpy(copy=True)
        result[output_meter] = values
        mapping.append(
            {
                "meter_id": output_meter,
                "source_meter": source_meter,
                "is_virtual": is_virtual,
                "scale_factor": scale,
                "day_shift": day_shift,
                "seed": seed,
            }
        )

    frame = pd.DataFrame(result, index=observed.index, dtype="float64")
    return frame, pd.DataFrame(mapping)


def build_query_windows(frame: pd.DataFrame) -> dict[str, pd.DataFrame]:
    if frame.empty:
        raise ValueError("load frame must not be empty")
    interval_hours = 0.25
    return {
        "15min": frame.copy(),
        "1h": frame.resample("1h").sum(min_count=1) * interval_hours,
        "24h": frame.resample("24h").sum(min_count=1) * interval_hours,
    }


def assign_feeders(meter_ids: list[str], feeder_size: int = 100) -> pd.DataFrame:
    if feeder_size <= 0:
        raise ValueError("feeder_size must be positive")
    return pd.DataFrame(
        {
            "meter_id": meter_ids,
            "region": ["R1"] * len(meter_ids),
            "feeder": [f"F{index // feeder_size + 1:04d}" for index in range(len(meter_ids))],
            "dr_group": [f"DR{index // 50 + 1:04d}" for index in range(len(meter_ids))],
        }
    )


def build_virtual_aggregate(
    observed: pd.DataFrame,
    target_meters: int,
    *,
    seed: int = 2026,
) -> tuple[pd.Series, pd.DataFrame]:
    """Build the exact deterministic virtual-population aggregate without
    materializing a wide target_meters-column DataFrame.

    The mapping is byte-for-byte equivalent to :func:`build_virtual_population`.
    """
    if observed.empty or observed.shape[1] == 0:
        raise ValueError("observed population must not be empty")
    if target_meters <= 0:
        raise ValueError("target_meters must be positive")

    base_columns = list(observed.columns)
    rows_per_day = 96
    aggregate = np.zeros(len(observed), dtype="float64")
    mapping: list[dict[str, object]] = []

    for index in range(target_meters):
        source_index = index % len(base_columns)
        source_meter = str(base_columns[source_index])
        output_meter = f"M{index + 1:05d}"
        is_virtual = index >= len(base_columns)
        source_values = observed.iloc[:, source_index].to_numpy()
        if is_virtual:
            scale = 0.8 + 0.4 * _stable_unit_interval(seed, index, "scale")
            available_days = max(1, len(observed) // rows_per_day)
            day_shift = int(_stable_unit_interval(seed, index, "shift") * available_days)
            values = np.roll(source_values, day_shift * rows_per_day) * scale
        else:
            scale = 1.0
            day_shift = 0
            values = source_values
        aggregate += values
        mapping.append(
            {
                "meter_id": output_meter,
                "source_meter": source_meter,
                "is_virtual": is_virtual,
                "scale_factor": scale,
                "day_shift": day_shift,
                "seed": seed,
            }
        )

    return pd.Series(aggregate, index=observed.index), pd.DataFrame(mapping)
