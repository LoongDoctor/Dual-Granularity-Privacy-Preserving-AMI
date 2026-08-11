from math import gcd

from ami.batched_benchmark import deterministic_randomness
from rdhpre.paillier import generate_keypair


def test_deterministic_randomness_is_reproducible_and_in_zn_star():
    public, _ = generate_keypair(1024)
    first = deterministic_randomness(public, 'batch-1-record-2')
    second = deterministic_randomness(public, 'batch-1-record-2')
    other = deterministic_randomness(public, 'batch-1-record-3')
    assert first == second
    assert first != other
    assert 1 <= first < public.n
    assert gcd(first, public.n) == 1
