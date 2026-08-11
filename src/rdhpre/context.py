"""Canonical authorization contexts for condition-scoped delegation."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Literal

Mode = Literal["item", "aggregate"]


def _length_prefix(value: bytes) -> bytes:
    return len(value).to_bytes(4, "big") + value


def _int_bytes(value: int) -> bytes:
    if value < 0:
        raise ValueError("integer fields must be non-negative")
    length = max(1, (value.bit_length() + 7) // 8)
    return value.to_bytes(length, "big")


@dataclass(frozen=True)
class AuthorizationContext:
    """All fields that define one cryptographic delegation condition.

    The encoding is versioned and length-prefixed.  This prevents ambiguous
    concatenations such as ``("ab", "c")`` and ``("a", "bc")`` from
    producing the same condition.
    """

    owner_id: str
    paillier_n: int
    label: str
    epoch: int
    mode: Mode
    ciphertext_digest: bytes
    set_digest: bytes | None = None

    def __post_init__(self) -> None:
        if not self.owner_id:
            raise ValueError("owner_id must not be empty")
        if self.paillier_n <= 1:
            raise ValueError("paillier_n must be greater than one")
        if self.epoch < 0:
            raise ValueError("epoch must be non-negative")
        if self.mode not in ("item", "aggregate"):
            raise ValueError("mode must be 'item' or 'aggregate'")
        if len(self.ciphertext_digest) != 32:
            raise ValueError("ciphertext digest must be 32 bytes")
        if self.mode == "item" and self.set_digest is not None:
            raise ValueError("item contexts must not contain a set digest")
        if self.mode == "aggregate":
            if self.set_digest is None or len(self.set_digest) != 32:
                raise ValueError("aggregate contexts require a 32-byte set digest")

    def canonical_bytes(self) -> bytes:
        fields = (
            b"RDHPRE-CONTEXT-v1",
            self.owner_id.encode("utf-8"),
            _int_bytes(self.paillier_n),
            self.label.encode("utf-8"),
            self.epoch.to_bytes(8, "big"),
            self.mode.encode("ascii"),
            self.ciphertext_digest,
            self.set_digest or b"",
        )
        return b"".join(_length_prefix(field) for field in fields)

    def tag(self) -> bytes:
        return sha256(self.canonical_bytes()).digest()
