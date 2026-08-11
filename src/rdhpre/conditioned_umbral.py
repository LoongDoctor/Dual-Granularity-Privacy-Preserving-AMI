"""Condition-derived Umbral wrapper.

Umbral 0.3.0 does not provide a native condition/tag argument.  This wrapper
uses a secret-key factory to derive a fresh delegating key for the complete
RD-HPRE authorization context.  Consequently, even a threshold proxy set
colluding with the receiver can expose at most that one condition key, not the
owner's long-term seed or keys for other ciphertext/epoch/mode contexts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from umbral import (
    Capsule,
    PublicKey,
    SecretKey,
    SecretKeyFactory,
    Signer,
    VerifiedCapsuleFrag,
    VerifiedKeyFrag,
    generate_kfrags,
    reencrypt,
)
from umbral.capsule import lambda_coeff
from umbral.dem import DEM
from umbral.hashing import hash_to_polynomial_arg, hash_to_shared_secret

from .context import AuthorizationContext


def _aad(context: AuthorizationContext, capsule: Capsule) -> bytes:
    return b"RDHPRE-DEM-AAD-v1" + context.canonical_bytes() + bytes(capsule)


@dataclass(frozen=True)
class ConditionToken:
    capsule: Capsule
    dem_ciphertext: bytes
    condition_public_key: PublicKey
    context_tag: bytes

    def serialized_sizes(self) -> dict[str, int]:
        return {
            "capsule_bytes": len(bytes(self.capsule)),
            "dem_ciphertext_bytes": len(self.dem_ciphertext),
            "condition_public_key_bytes": len(bytes(self.condition_public_key)),
            "context_tag_bytes": len(self.context_tag),
        }


@dataclass(frozen=True)
class Delegation:
    context_tag: bytes
    epoch: int
    condition_public_key: PublicKey
    receiving_public_key: PublicKey
    verifying_public_key: PublicKey
    threshold: int
    kfrags: tuple[VerifiedKeyFrag, ...]

    def reencrypt(
        self, token: ConditionToken, count: int | None = None
    ) -> tuple[VerifiedCapsuleFrag, ...]:
        if token.context_tag != self.context_tag:
            raise PermissionError("delegation condition does not match token")
        if token.condition_public_key != self.condition_public_key:
            raise PermissionError("delegation public key does not match token")
        use_count = self.threshold if count is None else count
        if use_count < self.threshold:
            raise ValueError("fewer capsule fragments than the threshold")
        if use_count > len(self.kfrags):
            raise ValueError("requested more fragments than available")

        verified: list[VerifiedCapsuleFrag] = []
        for kfrag in self.kfrags[:use_count]:
            cfrag = reencrypt(token.capsule, kfrag)
            # Re-run receiver-side verification rather than trusting the wrapper type.
            verified.append(
                cfrag.cfrag.verify(
                    capsule=token.capsule,
                    verifying_pk=self.verifying_public_key,
                    delegating_pk=self.condition_public_key,
                    receiving_pk=self.receiving_public_key,
                )
            )
        return tuple(verified)


class ConditionKeyAuthority:
    def __init__(self, factory: SecretKeyFactory, signer: Signer):
        self._factory = factory
        self._signer = signer

    @classmethod
    def random(cls) -> "ConditionKeyAuthority":
        signing_secret = SecretKey.random()
        return cls(SecretKeyFactory.random(), Signer(signing_secret))

    @property
    def verifying_public_key(self) -> PublicKey:
        return self._signer.verifying_key()

    def secret_key(self, context: AuthorizationContext) -> SecretKey:
        return self._factory.make_key(b"RDHPRE-CONDITION-v1/" + context.tag())

    def public_key(self, context: AuthorizationContext) -> PublicKey:
        return self.secret_key(context).public_key()

    def encapsulate(
        self, context: AuthorizationContext, payload: bytes
    ) -> ConditionToken:
        condition_public_key = self.public_key(context)
        capsule, key_seed = Capsule.from_public_key(condition_public_key)
        ciphertext = DEM(bytes(key_seed)).encrypt(payload, authenticated_data=_aad(context, capsule))
        return ConditionToken(
            capsule=capsule,
            dem_ciphertext=ciphertext,
            condition_public_key=condition_public_key,
            context_tag=context.tag(),
        )

    def delegate(
        self,
        context: AuthorizationContext,
        receiving_public_key: PublicKey,
        threshold: int,
        shares: int,
    ) -> Delegation:
        condition_secret_key = self.secret_key(context)
        kfrags = generate_kfrags(
            delegating_sk=condition_secret_key,
            receiving_pk=receiving_public_key,
            signer=self._signer,
            threshold=threshold,
            shares=shares,
            sign_delegating_key=True,
            sign_receiving_key=True,
        )
        return Delegation(
            context_tag=context.tag(),
            epoch=context.epoch,
            condition_public_key=condition_secret_key.public_key(),
            receiving_public_key=receiving_public_key,
            verifying_public_key=self.verifying_public_key,
            threshold=threshold,
            kfrags=tuple(kfrags),
        )


class Delegatee:
    def __init__(self, secret_key: SecretKey):
        self.secret_key = secret_key
        self.public_key = secret_key.public_key()

    @classmethod
    def random(cls) -> "Delegatee":
        return cls(SecretKey.random())

    def decapsulate(
        self,
        token: ConditionToken,
        cfrags: Sequence[VerifiedCapsuleFrag],
        context: AuthorizationContext,
    ) -> bytes:
        if token.context_tag != context.tag():
            raise ValueError("token context tag mismatch")
        key_seed = token.capsule.open_reencrypted(
            receiving_sk=self.secret_key,
            delegating_pk=token.condition_public_key,
            cfrags=[cfrag.cfrag for cfrag in cfrags],
        )
        return DEM(bytes(key_seed)).decrypt(
            token.dem_ciphertext,
            authenticated_data=_aad(context, token.capsule),
        )


def recover_condition_secret_from_collusion(
    kfrags: Sequence[VerifiedKeyFrag], receiving_secret_key: SecretKey
) -> SecretKey:
    """Demonstrate Umbral's full proxy-set/receiver collusion exposure.

    This function is deliberately included as an adversarial regression test.
    It reconstructs the derived *condition key*.  RD-HPRE limits the effect by
    deriving a fresh key from a one-way factory for the exact ciphertext,
    epoch, authorization mode and label/set digest.
    """
    if not kfrags:
        raise ValueError("at least one key fragment is required")
    raw = [verified.kfrag for verified in kfrags]
    precursor = raw[0].precursor
    if any(fragment.precursor != precursor for fragment in raw[1:]):
        raise ValueError("key fragments are not from the same delegation")

    receiver_public_point = receiving_secret_key.public_key().point()
    dh_point = precursor * receiving_secret_key.secret_scalar()
    d = hash_to_shared_secret(precursor, receiver_public_point, dh_point)
    xs = [
        hash_to_polynomial_arg(precursor, receiver_public_point, dh_point, fragment.id)
        for fragment in raw
    ]
    terms = [fragment.key * lambda_coeff(xs, index) for index, fragment in enumerate(raw)]
    constant = sum(terms[1:], terms[0])
    return SecretKey(constant * d)
