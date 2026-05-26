import unittest

from segdreadpy.utils import bcd_int, hex_nibbles, sample_byte_count, uint_item


class UtilsTest(unittest.TestCase):
    def test_hex_nibbles_are_one_based(self):
        data = bytes([0x12, 0xAB, 0xF0])

        self.assertEqual(hex_nibbles(data, 1, 6), "12ABF0")
        self.assertEqual(hex_nibbles(data, 2, 3), "2AB")

    def test_bcd_int_and_uint_item_match_libsegd_conventions(self):
        data = bytes([0x80, 0x58, 0xFF])

        self.assertEqual(bcd_int(data, 1, 4), 8058)
        self.assertEqual(bcd_int(data, 5, 2), -1)
        self.assertEqual(uint_item(data, 1, 4), 0x8058)

    def test_sample_byte_count_handles_20_bit_samples(self):
        self.assertEqual(sample_byte_count(8015, 4), 10)
        self.assertEqual(sample_byte_count(8058, 3), 12)


if __name__ == "__main__":
    unittest.main()
