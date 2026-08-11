import pytest

from ami.encoding import FixedPointCodec


def test_fixed_point_round_trip_and_quantization_bound():
    codec = FixedPointCodec(scale=1000)
    values = [0.1234, 1.2345, 7.8901]
    encoded = [codec.encode(value) for value in values]
    recovered = codec.decode_sum(sum(encoded))
    exact = sum(values)

    assert abs(recovered - exact) <= len(values) / (2 * codec.scale)


def test_no_wraparound_guard_rejects_oversized_aggregate():
    codec = FixedPointCodec(scale=1000)
    with pytest.raises(OverflowError, match="wraparound"):
        codec.assert_no_wraparound(encoded_sum=51, modulus=100)
