"""Minimal Paillier implementation exposing encryption randomness."""

from __future__ import annotations

from dataclasses import dataclass
from math import gcd, lcm
from secrets import randbelow
from typing import Iterable

from cryptography.hazmat.primitives.asymmetric import rsa

try:
    import gmpy2
except ImportError:  # pragma: no cover - fallback remains functional
    gmpy2 = None


def _powmod(base: int, exponent: int, modulus: int) -> int:
    if gmpy2 is not None:
        return int(gmpy2.powmod(base, exponent, modulus))
    return pow(base, exponent, modulus)


def _mod_inverse(value: int, modulus: int) -> int:
    if gmpy2 is not None:
        inverse = gmpy2.invert(value, modulus)
        if inverse == 0:
            raise ValueError("value is not invertible modulo modulus")
        return int(inverse)
    return pow(value, -1, modulus)



@dataclass(frozen=True)
class PaillierPublicKey:
    n: int
    g: int

    @property
    def n_squared(self) -> int:
        return self.n * self.n

    @property
    def modulus_bytes(self) -> int:
        return (self.n.bit_length() + 7) // 8

    @property
    def ciphertext_bytes(self) -> int:
        return (self.n_squared.bit_length() + 7) // 8


@dataclass(frozen=True)
class PaillierPrivateKey:
    public_key: PaillierPublicKey
    lambda_n: int
    mu_n: int
    p: int
    q: int


def _L(value: int, n: int) -> int:
    if (value - 1) % n != 0:
        raise ValueError("Paillier L function received an invalid value")
    return (value - 1) // n


def generate_keypair(bits: int = 2048) -> tuple[PaillierPublicKey, PaillierPrivateKey]:
    if bits < 1024:
        raise ValueError("Paillier modulus must be at least 1024 bits in this artifact")
    rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=bits)
    numbers = rsa_key.private_numbers()
    p, q = numbers.p, numbers.q
    n = p * q
    g = n + 1
    lambda_n = lcm(p - 1, q - 1)
    n_squared = n * n
    l_value = _L(_powmod(g, lambda_n, n_squared), n) % n
    mu_n = _mod_inverse(l_value, n)
    public = PaillierPublicKey(n=n, g=g)
    private = PaillierPrivateKey(
        public_key=public,
        lambda_n=lambda_n,
        mu_n=mu_n,
        p=p,
        q=q,
    )
    return public, private


def sample_randomness(public_key: PaillierPublicKey) -> int:
    while True:
        rho = randbelow(public_key.n - 1) + 1
        if gcd(rho, public_key.n) == 1:
            return rho


def encrypt(
    public_key: PaillierPublicKey,
    message: int,
    randomness: int | None = None,
) -> tuple[int, int]:
    if not 0 <= message < public_key.n:
        raise ValueError("message must be in Z_n")
    rho = sample_randomness(public_key) if randomness is None else randomness
    if not 1 <= rho < public_key.n or gcd(rho, public_key.n) != 1:
        raise ValueError("randomness must be in Z_n^*")
    n, n_squared = public_key.n, public_key.n_squared
    ciphertext = (
        _powmod(public_key.g, message, n_squared) * _powmod(rho, n, n_squared)
    ) % n_squared
    return ciphertext, rho


def decrypt(private_key: PaillierPrivateKey, ciphertext: int) -> int:
    public = private_key.public_key
    if not 0 <= ciphertext < public.n_squared:
        raise ValueError("ciphertext outside Z_(n^2)")
    value = _powmod(ciphertext, private_key.lambda_n, public.n_squared)
    return (_L(value, public.n) * private_key.mu_n) % public.n


def open_with_randomness(
    public_key: PaillierPublicKey,
    ciphertext: int,
    randomness: int,
) -> int:
    """Open a Paillier ciphertext using the exact encryption randomness."""
    if not 0 <= ciphertext < public_key.n_squared:
        raise ValueError("ciphertext outside Z_(n^2)")
    if not 1 <= randomness < public_key.n or gcd(randomness, public_key.n) != 1:
        raise ValueError("opening randomness must be in Z_n^*")
    random_layer = _powmod(randomness, public_key.n, public_key.n_squared)
    value = ciphertext * _mod_inverse(random_layer, public_key.n_squared)
    value %= public_key.n_squared
    if value % public_key.n != 1:
        raise ValueError("opening randomness does not match the ciphertext")
    return _L(value, public_key.n) % public_key.n


def aggregate_ciphertexts(
    public_key: PaillierPublicKey, ciphertexts: Iterable[int]
) -> int:
    result = 1
    count = 0
    for ciphertext in ciphertexts:
        if not 0 <= ciphertext < public_key.n_squared:
            raise ValueError("ciphertext outside Z_(n^2)")
        result = (result * ciphertext) % public_key.n_squared
        count += 1
    if count == 0:
        raise ValueError("cannot aggregate an empty ciphertext set")
    return result


def aggregate_randomness(
    public_key: PaillierPublicKey, randomness_values: Iterable[int]
) -> int:
    result = 1
    count = 0
    for randomness in randomness_values:
        if not 1 <= randomness < public_key.n or gcd(randomness, public_key.n) != 1:
            raise ValueError("opening randomness must be in Z_n^*")
        result = (result * randomness) % public_key.n
        count += 1
    if count == 0:
        raise ValueError("cannot aggregate an empty randomness set")
    return result
