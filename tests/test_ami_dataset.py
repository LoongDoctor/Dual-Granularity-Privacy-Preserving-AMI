from pathlib import Path

import pandas as pd

from ami.dataset import DatasetSpec, load_electricity_load_diagrams


def test_loads_uci_semicolon_decimal_comma_fixture(tmp_path: Path):
    source = tmp_path / "LD2011_2014.txt"
    source.write_text(
        "timestamp;MT_001;MT_002\n"
        "2014-01-01 00:00:00;1,250;0,500\n"
        "2014-01-01 00:15:00;1,500;0,750\n",
        encoding="utf-8",
    )

    frame = load_electricity_load_diagrams(source)

    assert list(frame.columns) == ["MT_001", "MT_002"]
    assert frame.index[0] == pd.Timestamp("2014-01-01 00:00:00")
    assert frame.loc[frame.index[1], "MT_001"] == 1.5
    assert frame.index.to_series().diff().dropna().unique().tolist() == [pd.Timedelta(minutes=15)]


def test_dataset_spec_has_reproducible_metadata():
    spec = DatasetSpec.uci_electricity_load_diagrams()
    assert spec.client_count == 370
    assert spec.interval_minutes == 15
    assert spec.license == "CC BY 4.0"
    assert spec.doi == "10.24432/C58C86"


def test_selected_slice_drops_clients_with_only_zero_load(tmp_path: Path):
    source = tmp_path / "LD2011_2014.txt"
    source.write_text(
        "timestamp;MT_ACTIVE;MT_NOT_YET_CREATED\n"
        "2014-01-01 00:00:00;1,000;0,000\n"
        "2014-01-01 00:15:00;2,000;0,000\n",
        encoding="utf-8",
    )
    frame = load_electricity_load_diagrams(source)
    assert list(frame.columns) == ["MT_ACTIVE"]
