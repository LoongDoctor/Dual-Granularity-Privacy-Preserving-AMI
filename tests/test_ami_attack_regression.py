from dataclasses import replace

import pytest

from ami.contexts import AMIItemScope
from rdhpre.scheme import DelegateeClient, Owner


def _record(owner: Owner, scope: AMIItemScope, epoch: int = 1):
    return owner.encrypt_item(message=1234, label=scope.canonical_label(), epoch=epoch)


def test_cross_meter_delegation_is_rejected():
    owner = Owner.create("gateway", paillier_bits=1024)
    bob = DelegateeClient.create("maintenance")
    first_scope = AMIItemScope("R1", "F1", "M1", "s", "e", "maintenance")
    second_scope = AMIItemScope("R1", "F1", "M2", "s", "e", "maintenance")
    first = _record(owner, first_scope)
    second = _record(owner, second_scope)
    delegation = owner.delegate(first.public.context, bob)
    cfrags = delegation.reencrypt(first.public.token)

    with pytest.raises(Exception):
        bob.open_item(second.public, cfrags)


def test_ciphertext_substitution_is_rejected_before_opening():
    owner = Owner.create("gateway", paillier_bits=1024)
    bob = DelegateeClient.create("maintenance")
    scope = AMIItemScope("R1", "F1", "M1", "s", "e", "maintenance")
    record = _record(owner, scope)
    delegation = owner.delegate(record.public.context, bob)
    cfrags = delegation.reencrypt(record.public.token)
    tampered = replace(record.public, ciphertext=(record.public.ciphertext + 1) % (record.public.n**2))

    with pytest.raises(ValueError, match="bound context"):
        bob.open_item(tampered, cfrags)
