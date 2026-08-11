"""Deterministic summary statistics for archived benchmark samples."""

from __future__ import annotations

import random
from statistics import mean, median, stdev
from typing import Iterable


def _percentile(sorted_values: list[float], percentile: float) -> float:
    if not sorted_values:
        raise ValueError("percentile of empty data")
    if len(sorted_values) == 1:
        return sorted_values[0]
    position = (len(sorted_values) - 1) * percentile
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    fraction = position - lower
    return sorted_values[lower] * (1 - fraction) + sorted_values[upper] * fraction


def summarize_samples(
    values: Iterable[float],
    *,
    bootstrap_rounds: int = 2000,
    seed: int = 20260714,
) -> dict[str, float | int]:
    samples = [float(value) for value in values]
    if not samples:
        raise ValueError("cannot summarize an empty sample")
    if bootstrap_rounds <= 0:
        raise ValueError("bootstrap_rounds must be positive")

    rng = random.Random(seed)
    bootstrap_means = []
    bootstrap_medians = []
    for _ in range(bootstrap_rounds):
        draw = [samples[rng.randrange(len(samples))] for _ in samples]
        bootstrap_means.append(mean(draw))
        bootstrap_medians.append(median(draw))
    bootstrap_means.sort()
    bootstrap_medians.sort()

    return {
        "count": len(samples),
        "mean": mean(samples),
        "median": median(samples),
        "stdev": stdev(samples) if len(samples) > 1 else 0.0,
        "min": min(samples),
        "max": max(samples),
        "p05": _percentile(sorted(samples), 0.05),
        "p95": _percentile(sorted(samples), 0.95),
        "ci95_low": _percentile(bootstrap_means, 0.025),
        "ci95_high": _percentile(bootstrap_means, 0.975),
        "ci95_mean_low": _percentile(bootstrap_means, 0.025),
        "ci95_mean_high": _percentile(bootstrap_means, 0.975),
        "ci95_median_low": _percentile(bootstrap_medians, 0.025),
        "ci95_median_high": _percentile(bootstrap_medians, 0.975),
    }
