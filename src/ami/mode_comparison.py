"""Exact communication and disclosure comparison between AMI release modes."""

from __future__ import annotations

import pandas as pd


def _size_lookup(sizes: pd.DataFrame, scheme: str, artifact: str) -> int:
    rows = sizes[(sizes["scheme"] == scheme) & (sizes["artifact"] == artifact)]
    if len(rows) != 1:
        raise ValueError(f"expected one size for {scheme}/{artifact}, found {len(rows)}")
    return int(rows.iloc[0]["bytes"])


def build_mode_comparison(
    sizes: pd.DataFrame,
    *,
    populations: list[int],
    bits: list[int],
    thresholds: list[str],
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for bit_size in bits:
        scheme = f"RD-HPRE-{bit_size}"
        ciphertext = _size_lookup(sizes, scheme, "paillier_ciphertext")
        token = sum(
            _size_lookup(sizes, scheme, artifact)
            for artifact in (
                "capsule_bytes",
                "dem_ciphertext_bytes",
                "condition_public_key_bytes",
                "context_tag_bytes",
            )
        )
        for threshold in thresholds:
            cfrags = _size_lookup(sizes, scheme, f"cfrags_{threshold.replace('/', 'of')}")
            per_release = ciphertext + token + cfrags
            for population in populations:
                if population <= 0:
                    raise ValueError("population must be positive")
                rows.extend(
                    [
                        {
                            "paillier_bits": bit_size,
                            "threshold": threshold,
                            "population": population,
                            "mode": "item-level-all-records",
                            "release_objects": population,
                            "release_bytes": population * per_release,
                            "exposed_item_openings": population,
                            "aggregate_values_disclosed": 0,
                            "derivation": "exact-from-serialized-artifact-sizes",
                        },
                        {
                            "paillier_bits": bit_size,
                            "threshold": threshold,
                            "population": population,
                            "mode": "aggregate-only",
                            "release_objects": 1,
                            "release_bytes": per_release,
                            "exposed_item_openings": 0,
                            "aggregate_values_disclosed": 1,
                            "derivation": "exact-from-serialized-artifact-sizes",
                        },
                    ]
                )
    return pd.DataFrame(rows)
