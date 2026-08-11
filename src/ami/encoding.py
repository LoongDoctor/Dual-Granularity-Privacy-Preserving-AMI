"""Fixed-point load encoding and no-wraparound checks."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FixedPointCodec:
    scale: int = 1000

    def __post_init__(self) -> None:
        if self.scale <= 0:
            raise ValueError("scale must be positive")

    def encode(self, value: float) -> int:
        if value < 0:
            raise ValueError("AMI load values must be nonnegative")
        return int(round(value * self.scale))

    def decode(self, encoded: int) -> float:
        return encoded / self.scale

    def decode_sum(self, encoded_sum: int) -> float:
        return self.decode(encoded_sum)

    def quantization_error_bound(self, count: int) -> float:
        if count < 0:
            raise ValueError("count must be nonnegative")
        return count / (2 * self.scale)

    @staticmethod
    def assert_no_wraparound(encoded_sum: int, modulus: int) -> None:
        if modulus <= 2:
            raise ValueError("modulus must exceed two")
        if abs(encoded_sum) >= modulus // 2:
            raise OverflowError("encoded aggregate would violate the no-wraparound bound")
