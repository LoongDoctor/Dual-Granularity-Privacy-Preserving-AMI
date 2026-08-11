from pathlib import Path

import pandas as pd

from ami.benchmark import run_paillier_trace_benchmark


def test_trace_benchmark_preserves_plaintext_aggregate_and_writes_rows(tmp_path: Path):
    frame = pd.DataFrame(
        {
            "M1": [0.25, 0.50],
            "M2": [1.25, 1.50],
            "M3": [0.75, 1.00],
        },
        index=pd.date_range("2014-01-01", periods=2, freq="15min"),
    )
    result = run_paillier_trace_benchmark(
        frame,
        populations=[2, 3],
        bit_sizes=[1024],
        repetitions=2,
        scale=1000,
        seed=1,
    )

    assert not result.measurements.empty
    assert set(result.correctness["matches_plaintext"]) == {True}
    assert set(result.measurements["operation"]) == {
        "batch_encrypt",
        "ciphertext_aggregate",
        "randomness_aggregate",
        "aggregate_open",
        "end_to_end_query",
    }
    assert set(result.correctness["population"]) == {2, 3}


def test_trace_benchmark_supports_operational_time_windows():
    index = pd.date_range("2014-01-01", periods=96, freq="15min")
    frame = pd.DataFrame({"M1": [1.0] * 96, "M2": [2.0] * 96}, index=index)
    result = run_paillier_trace_benchmark(
        frame,
        populations=[2],
        bit_sizes=[1024],
        repetitions=1,
        scale=1000,
        windows=["15min", "1h", "24h"],
    )
    assert set(result.correctness["window"]) == {"15min", "1h", "24h"}
    assert set(result.correctness[result.correctness["window"] == "15min"]["quantity_unit"]) == {"kW"}
    assert set(result.correctness[result.correctness["window"] != "15min"]["quantity_unit"]) == {"kWh"}
    recovered = result.correctness.set_index("window")["decoded_value"].to_dict()
    assert recovered["15min"] == 3.0
    assert recovered["1h"] == 3.0
    assert recovered["24h"] == 72.0
