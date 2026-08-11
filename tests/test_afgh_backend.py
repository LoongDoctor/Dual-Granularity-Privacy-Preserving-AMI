import importlib


def test_afgh_backend_imports_with_locked_dependencies() -> None:
    module = importlib.import_module("rdhpre.afgh")

    assert callable(module.generate_keypair)
    assert callable(module.encapsulate)
    assert callable(module.reencrypt)

    alice_public, alice_secret = module.generate_keypair()
    bob_public, bob_secret = module.generate_keypair()
    capsule, expected_key = module.encapsulate(alice_public)
    rekey = module.generate_rekey(alice_secret, bob_public)
    transformed = module.reencrypt(rekey, capsule)

    assert module.decapsulate_reencrypted(bob_secret, transformed) == expected_key
