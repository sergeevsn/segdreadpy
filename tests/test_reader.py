import unittest

from segdreadpy import SegDFile


def set_nibbles(buf: bytearray, pos: int, text: str) -> None:
    for offset, char in enumerate(text.upper(), start=pos - 1):
        value = int(char, 16)
        byte_index = offset // 2
        if offset % 2 == 0:
            buf[byte_index] = (buf[byte_index] & 0x0F) | (value << 4)
        else:
            buf[byte_index] = (buf[byte_index] & 0xF0) | value


class ReaderTest(unittest.TestCase):
    def test_parse_minimal_legacy_headers(self):
        general = bytearray(32)
        set_nibbles(general, 1, "0001")
        set_nibbles(general, 5, "8058")
        set_nibbles(general, 23, "0")
        set_nibbles(general, 33, "13")
        set_nibbles(general, 35, "0001")
        set_nibbles(general, 45, "10")
        set_nibbles(general, 52, "001")
        set_nibbles(general, 55, "01")
        set_nibbles(general, 57, "01")
        set_nibbles(general, 59, "00")
        set_nibbles(general, 61, "00")
        set_nibbles(general, 63, "00")

        channel_set = bytearray(32)
        set_nibbles(channel_set, 1, "01")
        set_nibbles(channel_set, 3, "01")
        set_nibbles(channel_set, 5, "0000")
        set_nibbles(channel_set, 9, "0002")
        set_nibbles(channel_set, 17, "0001")
        set_nibbles(channel_set, 21, "1")
        set_nibbles(channel_set, 23, "0")

        segd = SegDFile.from_bytes(bytes(general + channel_set), headers_only=True)

        self.assertEqual(segd.general.format_code, 8058)
        self.assertEqual(segd.general.file_number, 1)
        self.assertEqual(segd.general.sample_interval_ms, 1.0)
        self.assertEqual(len(segd.channel_sets), 1)
        self.assertEqual(segd.channel_sets[0].channel_count, 1)


if __name__ == "__main__":
    unittest.main()
