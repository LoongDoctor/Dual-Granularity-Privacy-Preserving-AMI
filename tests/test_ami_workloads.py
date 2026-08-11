import numpy as np
import pandas as pd

from ami.workloads import build_virtual_population, build_query_windows


def _base_frame() -> pd.DataFrame:
    index = pd.date_range("2014-01-01", periods=192, freq="15min")
    return pd.DataFrame(
        {
            "MT_001": np.linspace(0.2, 1.0, len(index)),
            "MT_002": np.linspace(1.1, 0.3, len(index)),
            "MT_003": np.full(len(index), 0.7),
        },
        index=index,
    )


def test_virtual_population_is_deterministic_and_preserves_nonnegative_loads():
    first, first_map = build_virtual_population(_base_frame(), target_meters=8, seed=7)
    second, second_map = build_virtual_population(_base_frame(), target_meters=8, seed=7)

    pd.testing.assert_frame_equal(first, second)
    pd.testing.assert_frame_equal(first_map, second_map)
    assert first.shape == (192, 8)
    assert (first.to_numpy() >= 0).all()
    assert first_map["source_meter"].nunique() == 3
    assert first_map["is_virtual"].sum() == 5


def test_query_windows_return_15min_1h_and_24h_sums():
    frame = _base_frame().iloc[:96]
    windows = build_query_windows(frame)

    assert set(windows) == {"15min", "1h", "24h"}
    assert windows["15min"].shape[0] == 96
    assert windows["1h"].shape[0] == 24
    assert windows["24h"].shape[0] == 1
    np.testing.assert_allclose(
        windows["1h"].iloc[0].to_numpy(), frame.iloc[:4].sum(axis=0).to_numpy() * 0.25
    )
    np.testing.assert_allclose(
        windows["24h"].iloc[0].to_numpy(), frame.sum(axis=0).to_numpy() * 0.25
    )


def test_virtual_aggregate_matches_materialized_population():
    from ami.workloads import build_virtual_aggregate

    observed = _base_frame()
    materialized, materialized_map = build_virtual_population(
        observed, target_meters=7, seed=17
    )
    aggregate, streaming_map = build_virtual_aggregate(
        observed, target_meters=7, seed=17
    )
    pd.testing.assert_series_equal(
        aggregate,
        materialized.sum(axis=1),
        check_names=False,
    )
    pd.testing.assert_frame_equal(streaming_map, materialized_map)
