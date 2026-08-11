"""Dataset metadata and parsers for smart-meter trace evaluation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from zipfile import ZipFile

import pandas as pd


@dataclass(frozen=True)
class DatasetSpec:
    name: str
    source_url: str
    doi: str
    license: str
    client_count: int
    interval_minutes: int
    original_period: str
    expected_member: str

    @classmethod
    def uci_electricity_load_diagrams(cls) -> "DatasetSpec":
        return cls(
            name="ElectricityLoadDiagrams20112014",
            source_url=(
                "https://archive.ics.uci.edu/dataset/321/"
                "electricityloaddiagrams20112014"
            ),
            doi="10.24432/C58C86",
            license="CC BY 4.0",
            client_count=370,
            interval_minutes=15,
            original_period="2011-01-01 through 2014-12-31",
            expected_member="LD2011_2014.txt",
        )

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _read_source(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".zip":
        spec = DatasetSpec.uci_electricity_load_diagrams()
        with ZipFile(path) as archive:
            names = archive.namelist()
            member = next(
                (name for name in names if Path(name).name == spec.expected_member),
                None,
            )
            if member is None:
                raise ValueError(
                    f"archive does not contain {spec.expected_member}; found {names[:8]}"
                )
            with archive.open(member) as stream:
                return pd.read_csv(stream, sep=";", decimal=",", low_memory=False)
    return pd.read_csv(path, sep=";", decimal=",", low_memory=False)


def load_electricity_load_diagrams(
    path: str | Path,
    *,
    start: str | None = None,
    end: str | None = None,
    max_clients: int | None = None,
) -> pd.DataFrame:
    """Load a UCI ElectricityLoadDiagrams20112014 text file or ZIP archive.

    Returns a wide frame indexed by a strictly increasing 15-minute timestamp.
    Values are numeric nonnegative load measurements.  Rows or columns that are
    entirely missing are removed, but remaining missing cells are rejected so
    that the experiment cannot silently change the canonical aggregate set.
    """

    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(source)
    raw = _read_source(source)
    if raw.shape[1] < 2:
        raise ValueError("dataset must contain one timestamp and at least one client")

    time_col = raw.columns[0]
    timestamps = pd.to_datetime(raw[time_col], errors="raise", dayfirst=False)
    data = raw.drop(columns=[time_col])
    data.columns = [str(column).strip() for column in data.columns]
    data = data.apply(pd.to_numeric, errors="coerce")
    data = data.dropna(axis=0, how="all").dropna(axis=1, how="all")
    if data.isna().any().any():
        missing = int(data.isna().sum().sum())
        raise ValueError(f"dataset contains {missing} unresolved missing load values")
    if (data < 0).any().any():
        raise ValueError("load values must be nonnegative")

    frame = data.set_axis(pd.DatetimeIndex(timestamps), axis=0).sort_index()
    if frame.index.has_duplicates:
        raise ValueError("dataset contains duplicate timestamps")
    if max_clients is not None:
        if max_clients <= 0:
            raise ValueError("max_clients must be positive")
        frame = frame.iloc[:, :max_clients]
    if start is not None or end is not None:
        frame = frame.loc[start:end]
    if frame.empty:
        raise ValueError("selected dataset slice is empty")
    frame = frame.loc[:, (frame != 0).any(axis=0)]
    if frame.shape[1] == 0:
        raise ValueError("selected dataset slice has no active clients")

    diffs = frame.index.to_series().diff().dropna()
    expected = pd.Timedelta(minutes=15)
    if not diffs.empty and not (diffs == expected).all():
        unexpected = diffs[diffs != expected].iloc[0]
        raise ValueError(f"timestamps are not uniformly 15 minutes: observed {unexpected}")
    return frame.astype("float64")
