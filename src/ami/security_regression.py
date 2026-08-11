"""Executable AMI context-misuse regression suite."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable

from rdhpre.scheme import DelegateeClient, Owner, ProxyService

from .contexts import AMIItemScope


@dataclass(frozen=True)
class AttackResult:
    attack_id: str
    rejected: bool
    exception_type: str
    message: str


def _expect_rejection(attack_id: str, action: Callable[[], object]) -> AttackResult:
    try:
        action()
    except Exception as exc:  # the artifact records the precise rejecting layer
        return AttackResult(attack_id, True, type(exc).__name__, str(exc))
    return AttackResult(attack_id, False, "", "attack was unexpectedly accepted")


def run_ami_attack_regressions(paillier_bits: int = 1024) -> list[AttackResult]:
    owner = Owner.create("ami-gateway", paillier_bits=paillier_bits)
    delegatee = DelegateeClient.create("authorized-operator")
    proxy = ProxyService()

    base_scope = AMIItemScope("R1", "F1", "M1", "T0", "T1", "maintenance")
    base = owner.encrypt_item(1234, base_scope.canonical_label(), epoch=7)
    base_delegation = owner.delegate(base.public.context, delegatee)
    base_cfrags = proxy.transform(base.public.token, base_delegation, active_epoch=7)

    def variant(scope: AMIItemScope):
        return owner.encrypt_item(1234, scope.canonical_label(), epoch=7)

    different_meter = variant(AMIItemScope("R1", "F1", "M2", "T0", "T1", "maintenance"))
    different_feeder = variant(AMIItemScope("R1", "F2", "M1", "T0", "T1", "maintenance"))
    different_window = variant(AMIItemScope("R1", "F1", "M1", "T1", "T2", "maintenance"))
    different_purpose = variant(AMIItemScope("R1", "F1", "M1", "T0", "T1", "billing-audit"))

    second = owner.encrypt_item(
        4321,
        AMIItemScope("R1", "F1", "M2", "T0", "T1", "maintenance").canonical_label(),
        epoch=7,
    )
    aggregate = owner.create_aggregate_only([base, second], epoch=7)
    aggregate_delegation = owner.delegate(aggregate.public.context, delegatee)
    aggregate_cfrags = proxy.transform(
        aggregate.public.token, aggregate_delegation, active_epoch=7
    )
    tampered_members = replace(aggregate.public, members=aggregate.public.members[:1])

    return [
        _expect_rejection(
            "cross-meter", lambda: delegatee.open_item(different_meter.public, base_cfrags)
        ),
        _expect_rejection(
            "cross-feeder", lambda: delegatee.open_item(different_feeder.public, base_cfrags)
        ),
        _expect_rejection(
            "cross-window", lambda: delegatee.open_item(different_window.public, base_cfrags)
        ),
        _expect_rejection(
            "cross-purpose", lambda: delegatee.open_item(different_purpose.public, base_cfrags)
        ),
        _expect_rejection(
            "item-to-aggregate",
            lambda: base_delegation.reencrypt(aggregate.public.token),
        ),
        _expect_rejection(
            "aggregate-to-item",
            lambda: aggregate_delegation.reencrypt(base.public.token),
        ),
        _expect_rejection(
            "aggregate-set-substitution",
            lambda: delegatee.open_aggregate(tampered_members, aggregate_cfrags),
        ),
        _expect_rejection(
            "stale-epoch-replay",
            lambda: proxy.transform(base.public.token, base_delegation, active_epoch=8),
        ),
    ]
