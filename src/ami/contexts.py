"""Canonical AMI labels embedded into the RD-HPRE authorization context."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json


def _canonical_json(payload: dict[str, object]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


@dataclass(frozen=True)
class AMIItemScope:
    region: str
    feeder: str
    meter: str
    window_start: str
    window_end: str
    purpose: str

    def __post_init__(self) -> None:
        for field, value in self.as_dict().items():
            if not value:
                raise ValueError(f"{field} must not be empty")

    def as_dict(self) -> dict[str, str]:
        return asdict(self)

    def canonical_label(self) -> str:
        return "ami:item:v1:" + _canonical_json(self.as_dict())


@dataclass(frozen=True)
class AMIAggregateScope:
    region: str
    feeder: str
    meters: tuple[str, ...]
    window_start: str
    window_end: str
    purpose: str

    def __post_init__(self) -> None:
        if not self.region or not self.feeder or not self.window_start or not self.window_end or not self.purpose:
            raise ValueError("aggregate operational fields must not be empty")
        if not self.meters:
            raise ValueError("aggregate scope requires at least one meter")
        if len(set(self.meters)) != len(self.meters):
            raise ValueError("aggregate meter set contains duplicates")

    def member_digest(self) -> str:
        canonical = "\n".join(sorted(self.meters)).encode("utf-8")
        return sha256(b"AMI-METER-SET-v1\n" + canonical).hexdigest()

    def canonical_label(self) -> str:
        payload = {
            "region": self.region,
            "feeder": self.feeder,
            "member_digest": self.member_digest(),
            "member_count": len(self.meters),
            "window_start": self.window_start,
            "window_end": self.window_end,
            "purpose": self.purpose,
        }
        return "ami:aggregate:v1:" + _canonical_json(payload)
