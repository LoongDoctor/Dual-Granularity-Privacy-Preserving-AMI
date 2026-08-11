import pandas as pd

from ami.trace_analysis import analyze_trace


def test_trace_analysis_produces_diurnal_customer_and_feeder_views():
    index = pd.date_range('2014-01-01', periods=192, freq='15min')
    frame = pd.DataFrame(
        {
            'M1': [1.0 + (i % 96) / 100 for i in range(192)],
            'M2': [2.0 + (i % 96) / 100 for i in range(192)],
            'M3': [3.0 + (i % 96) / 100 for i in range(192)],
            'M4': [4.0 + (i % 96) / 100 for i in range(192)],
        },
        index=index,
    )
    result = analyze_trace(frame, feeder_size=2, top_clients=3)
    assert len(result.aggregate_timeseries) == 192
    assert set(result.diurnal_profile['day_type']) <= {'weekday', 'weekend'}
    assert len(result.customer_statistics) == 4
    assert result.load_shape_matrix['client_id'].nunique() == 3
    assert result.feeder_profile['feeder'].nunique() == 2
