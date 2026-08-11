"""End-to-end RD-HPRE prototype with item and aggregate-only authorization."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from math import gcd
from typing import Iterable, Sequence

from umbral import VerifiedCapsuleFrag

from .conditioned_umbral import (
    ConditionKeyAuthority,
    ConditionToken,
    Delegatee,
    Delegation,
)
from .context import AuthorizationContext
from .paillier import (
    PaillierPrivateKey,
    PaillierPublicKey,
    aggregate_ciphertexts,
    aggregate_randomness,
    encrypt,
    generate_keypair,
    open_with_randomness,
)


def _fixed_int(value: int, length: int) -> bytes:
    return value.to_bytes(length, "big")


def _ciphertext_digest(n: int, ciphertext: int) -> bytes:
    length = ((n * n).bit_length() + 7) // 8
    return sha256(_fixed_int(ciphertext, length)).digest()


def _member_set_digest(members: Iterable["AggregateMember"]) -> bytes:
    encoded = []
    for member in members:
        label = member.label.encode("utf-8")
        digest = _ciphertext_digest(member.n, member.ciphertext)
        encoded.append(len(label).to_bytes(4, "big") + label + digest)
    return sha256(b"RDHPRE-SET-v1" + b"".join(sorted(encoded))).digest()


def _encode_randomness(public: PaillierPublicKey, randomness: int) -> bytes:
    return randomness.to_bytes(public.modulus_bytes, "big")


def _decode_randomness(public: PaillierPublicKey, payload: bytes) -> int:
    if len(payload) != public.modulus_bytes:
        raise ValueError("opening payload has an invalid length")
    randomness = int.from_bytes(payload, "big")
    if not 1 <= randomness < public.n or gcd(randomness, public.n) != 1:
        raise ValueError("opening payload is not in Z_n^*")
    return randomness


@dataclass(frozen=True)
class PublicRecord:
    owner_id: str
    n: int
    ciphertext: int
    label: str
    epoch: int
    context: AuthorizationContext
    token: ConditionToken


@dataclass(frozen=True)
class PrivateRecord:
    public: PublicRecord
    randomness: int


@dataclass(frozen=True)
class AggregateMember:
    n: int
    label: str
    ciphertext: int


@dataclass(frozen=True)
class PublicAggregate:
    owner_id: str
    n: int
    aggregate_ciphertext: int
    members: tuple[AggregateMember, ...]
    epoch: int
    context: AuthorizationContext
    token: ConditionToken


@dataclass(frozen=True)
class PrivateAggregate:
    public: PublicAggregate
    aggregate_randomness: int


class Owner:
    def __init__(
        self,
        owner_id: str,
        paillier_public: PaillierPublicKey,
        paillier_private: PaillierPrivateKey,
        authority: ConditionKeyAuthority,
    ):
        self.owner_id = owner_id
        self.paillier_public = paillier_public
        self.paillier_private = paillier_private
        self.authority = authority

    @classmethod
    def create(cls, owner_id: str, paillier_bits: int = 2048) -> "Owner":
        public, private = generate_keypair(paillier_bits)
        return cls(owner_id, public, private, ConditionKeyAuthority.random())

    def _item_context(self, ciphertext: int, label: str, epoch: int) -> AuthorizationContext:
        return AuthorizationContext(
            owner_id=self.owner_id,
            paillier_n=self.paillier_public.n,
            label=label,
            epoch=epoch,
            mode="item",
            ciphertext_digest=_ciphertext_digest(self.paillier_public.n, ciphertext),
        )

    def encrypt_item(self, message: int, label: str, epoch: int) -> PrivateRecord:
        ciphertext, randomness = encrypt(self.paillier_public, message)
        context = self._item_context(ciphertext, label, epoch)
        token = self.authority.encapsulate(
            context, _encode_randomness(self.paillier_public, randomness)
        )
        public = PublicRecord(
            owner_id=self.owner_id,
            n=self.paillier_public.n,
            ciphertext=ciphertext,
            label=label,
            epoch=epoch,
            context=context,
            token=token,
        )
        return PrivateRecord(public=public, randomness=randomness)

    def delegate(
        self,
        context: AuthorizationContext,
        delegatee: "DelegateeClient",
        threshold: int = 1,
        shares: int = 1,
    ) -> Delegation:
        return self.authority.delegate(
            context=context,
            receiving_public_key=delegatee.crypto.public_key,
            threshold=threshold,
            shares=shares,
        )

    def create_aggregate_only(
        self, records: Sequence[PrivateRecord], epoch: int
    ) -> PrivateAggregate:
        if not records:
            raise ValueError("aggregate requires at least one record")
        if any(record.public.owner_id != self.owner_id for record in records):
            raise ValueError("all aggregate records must have the same owner")
        if any(record.public.n != self.paillier_public.n for record in records):
            raise ValueError("all aggregate records must use the same Paillier modulus")
        if any(record.public.epoch != epoch for record in records):
            raise ValueError("all aggregate records must be in the aggregate epoch")

        members = tuple(
            AggregateMember(
                n=record.public.n,
                label=record.public.label,
                ciphertext=record.public.ciphertext,
            )
            for record in records
        )
        aggregate_ciphertext = aggregate_ciphertexts(
            self.paillier_public, [member.ciphertext for member in members]
        )
        rho_sum = aggregate_randomness(
            self.paillier_public, [record.randomness for record in records]
        )
        set_digest = _member_set_digest(members)
        context = AuthorizationContext(
            owner_id=self.owner_id,
            paillier_n=self.paillier_public.n,
            label=f"aggregate:{set_digest.hex()}",
            epoch=epoch,
            mode="aggregate",
            ciphertext_digest=_ciphertext_digest(
                self.paillier_public.n, aggregate_ciphertext
            ),
            set_digest=set_digest,
        )
        token = self.authority.encapsulate(
            context, _encode_randomness(self.paillier_public, rho_sum)
        )
        public = PublicAggregate(
            owner_id=self.owner_id,
            n=self.paillier_public.n,
            aggregate_ciphertext=aggregate_ciphertext,
            members=members,
            epoch=epoch,
            context=context,
            token=token,
        )
        return PrivateAggregate(public=public, aggregate_randomness=rho_sum)

    def open_public_record_with_randomness(
        self, record: PublicRecord, randomness: int
    ) -> int:
        public = PaillierPublicKey(n=record.n, g=record.n + 1)
        return open_with_randomness(public, record.ciphertext, randomness)


class DelegateeClient:
    def __init__(self, delegatee_id: str, crypto: Delegatee):
        self.delegatee_id = delegatee_id
        self.crypto = crypto

    @classmethod
    def create(cls, delegatee_id: str) -> "DelegateeClient":
        return cls(delegatee_id, Delegatee.random())

    def recover_opening(
        self,
        token: ConditionToken,
        context: AuthorizationContext,
        cfrags: Sequence[VerifiedCapsuleFrag],
    ) -> int:
        public = PaillierPublicKey(n=context.paillier_n, g=context.paillier_n + 1)
        payload = self.crypto.decapsulate(token, cfrags, context)
        return _decode_randomness(public, payload)

    def open_item(
        self, record: PublicRecord, cfrags: Sequence[VerifiedCapsuleFrag]
    ) -> int:
        expected = AuthorizationContext(
            owner_id=record.owner_id,
            paillier_n=record.n,
            label=record.label,
            epoch=record.epoch,
            mode="item",
            ciphertext_digest=_ciphertext_digest(record.n, record.ciphertext),
        )
        if expected != record.context:
            raise ValueError("public record fields do not match the bound context")
        randomness = self.recover_opening(record.token, expected, cfrags)
        public = PaillierPublicKey(n=record.n, g=record.n + 1)
        return open_with_randomness(public, record.ciphertext, randomness)

    def open_aggregate(
        self, aggregate: PublicAggregate, cfrags: Sequence[VerifiedCapsuleFrag]
    ) -> int:
        public = PaillierPublicKey(n=aggregate.n, g=aggregate.n + 1)
        recomputed_ciphertext = aggregate_ciphertexts(
            public, [member.ciphertext for member in aggregate.members]
        )
        if recomputed_ciphertext != aggregate.aggregate_ciphertext:
            raise ValueError("aggregate ciphertext does not match its member set")
        set_digest = _member_set_digest(aggregate.members)
        expected = AuthorizationContext(
            owner_id=aggregate.owner_id,
            paillier_n=aggregate.n,
            label=f"aggregate:{set_digest.hex()}",
            epoch=aggregate.epoch,
            mode="aggregate",
            ciphertext_digest=_ciphertext_digest(
                aggregate.n, aggregate.aggregate_ciphertext
            ),
            set_digest=set_digest,
        )
        if expected != aggregate.context:
            raise ValueError("aggregate fields do not match the bound context")
        randomness = self.recover_opening(aggregate.token, expected, cfrags)
        return open_with_randomness(
            public, aggregate.aggregate_ciphertext, randomness
        )


class ProxyService:
    def transform(
        self,
        token: ConditionToken,
        delegation: Delegation,
        active_epoch: int,
        count: int | None = None,
    ) -> tuple[VerifiedCapsuleFrag, ...]:
        if delegation.epoch != active_epoch:
            raise PermissionError("delegation epoch is not active")
        return delegation.reencrypt(token, count=count)
