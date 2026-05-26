import struct
import unittest

import numpy as np

from segdreadpy.decoders import decode_samples


class DecodersTest(unittest.TestCase):
    def test_decode_big_endian_ieee_float(self):
        raw = struct.pack(">ff", 1.25, -2.5)

        samples = decode_samples(8058, raw, 2)

        np.testing.assert_allclose(samples, np.array([1.25, -2.5], dtype=np.float32))

    def test_decode_little_endian_ieee_float(self):
        raw = struct.pack("<ff", 3.5, -4.25)

        samples = decode_samples(9058, raw, 2)

        np.testing.assert_allclose(samples, np.array([3.5, -4.25], dtype=np.float32))

    def test_decode_signed_24_bit_integer(self):
        raw = bytes([0x00, 0x00, 0x01, 0xFF, 0xFF, 0xFF])

        samples = decode_samples(8036, raw, 2)

        np.testing.assert_allclose(samples, np.array([1.0, -1.0], dtype=np.float32))

    def test_multiplier_power_is_applied(self):
        raw = struct.pack(">f", 2.0)

        samples = decode_samples(8058, raw, 1, multiplier_power=3)

        np.testing.assert_allclose(samples, np.array([16.0], dtype=np.float32))


if __name__ == "__main__":
    unittest.main()
