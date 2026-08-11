"""AFGH-style single-hop unidirectional PRE-KEM baseline on BLS12-381.

This is an executable *CPA-level* baseline derived from the second-level AFGH
construction.  It is not used to substantiate the concrete CCA claim of the
RD-HPRE wrapper; its purpose is security-matched-at-128-bit performance
comparison with a conventional pairing-based PRE design.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from secrets import randbelow

from py_ecc.bls.point_compression import compress_G1, compress_G2
from py_ecc.fields import optimized_bls12_381_FQ12 as FQ12
from py_ecc.optimized_bls12_381 import (
    G1,
    G2,
    curve_order,
    multiply,
    pairing,
)

G1Point = tuple
G2Point = tuple


def _random_scalar() -> int:
    return randbelow(curve_order - 1) + 1


def _serialize_g1(point: G1Point) -> bytes:
    return int(compress_G1(point)).to_bytes(48, "big")


def _serialize_g2(point: G2Point) -> bytes:
    c0, c1 = compress_G2(point)
    return int(c0).to_bytes(48, "big") + int(c1).to_bytes(48, "big")


def _serialize_gt(value: FQ12) -> bytes:
    return b"".join(int(coefficient).to_bytes(48, "big") for coefficient in value.coeffs)


def _derive_key(shared: FQ12) -> bytes:
    return sha256(b"AFGH-KEM-v1" + _serialize_gt(shared)).digest()


@dataclass(frozen=True)
class AFGHSecretKey:
    scalar: int


@dataclass(frozen=True)
class AFGHPublicKey:
    g1_component: G1Point
    g2_component: G2Point


@dataclass(frozen=True)
class AFGHCapsule:
    point: G1Point

    def to_bytes(self) -> bytes:
        return _serialize_g1(self.point)

    def serialized_size(self) -> int:
        return len(self.to_bytes())


@dataclass(frozen=True)
class AFGHReKey:
    point: G2Point

    def to_bytes(self) -> bytes:
        return _serialize_g2(self.point)

    def serialized_size(self) -> int:
        return len(self.to_bytes())


@dataclass(frozen=True)
class AFGHTransformedCapsule:
    value: FQ12

    def to_bytes(self) -> bytes:
        return _serialize_gt(self.value)

    def serialized_size(self) -> int:
        return len(self.to_bytes())


def generate_keypair() -> tuple[AFGHPublicKey, AFGHSecretKey]:
    secret = _random_scalar()
    public = AFGHPublicKey(
        g1_component=multiply(G1, secret),
        g2_component=multiply(G2, secret),
    )
    return public, AFGHSecretKey(secret)


def encapsulate(public_key: AFGHPublicKey) -> tuple[AFGHCapsule, bytes]:
    randomness = _random_scalar()
    capsule = AFGHCapsule(multiply(public_key.g1_component, randomness))
    shared = pairing(G2, multiply(G1, randomness))
    return capsule, _derive_key(shared)


def decapsulate_original(secret_key: AFGHSecretKey, capsule: AFGHCapsule) -> bytes:
    inverse = pow(secret_key.scalar, -1, curve_order)
    shared = pairing(G2, capsule.point) ** inverse
    return _derive_key(shared)


def generate_rekey(
    delegating_secret_key: AFGHSecretKey, receiving_public_key: AFGHPublicKey
) -> AFGHReKey:
    inverse = pow(delegating_secret_key.scalar, -1, curve_order)
    return AFGHReKey(multiply(receiving_public_key.g2_component, inverse))


def reencrypt(
    rekey: AFGHReKey, capsule: AFGHCapsule
) -> AFGHTransformedCapsule:
    return AFGHTransformedCapsule(pairing(rekey.point, capsule.point))


def decapsulate_reencrypted(
    receiving_secret_key: AFGHSecretKey,
    transformed_capsule: AFGHTransformedCapsule,
) -> bytes:
    inverse = pow(receiving_secret_key.scalar, -1, curve_order)
    shared = transformed_capsule.value ** inverse
    return _derive_key(shared)
