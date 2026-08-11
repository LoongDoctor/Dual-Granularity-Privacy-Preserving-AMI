from rdhpre.paillier import _mod_inverse, _powmod


def test_accelerated_big_integer_backend_matches_python_arithmetic():
    assert _powmod(5, 117, 19) == pow(5, 117, 19)
    assert _mod_inverse(7, 40) == pow(7, -1, 40)
