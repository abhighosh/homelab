import importlib.util
from pathlib import Path
import struct
import unittest

spec = importlib.util.spec_from_file_location('prepare_pe', Path(__file__).with_name('prepare-proton-executable.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def sample_image():
    data = bytearray(2048)
    data[:2] = b'MZ'
    struct.pack_into('<I', data, 60, 128)
    data[128:132] = b'PE\0\0'
    struct.pack_into('<HH', data, 132, 0x8664, 1)
    struct.pack_into('<H', data, 148, 240)
    opt = 152
    struct.pack_into('<H', data, opt, 0x20b)
    struct.pack_into('<Q', data, opt + 24, 0x140000000)
    struct.pack_into('<II', data, opt + 112 + 5 * 8, 0x1100, 12)
    section = opt + 240
    for offset, value in [(8, 1024), (12, 0x1000), (16, 1024), (20, 512)]:
        struct.pack_into('<I', data, section + offset, value)
    struct.pack_into('<IIHH', data, 768, 0x1000, 12, 0xA080, 0)
    struct.pack_into('<Q', data, 640, 0x140012345)
    return data


class RebaseTests(unittest.TestCase):
    def test_relocates_copy_without_changing_original(self):
        original = sample_image()
        untouched = bytes(original)
        result, count = module.rebase_pe64(original)
        self.assertEqual(bytes(original), untouched)
        self.assertEqual(count, 1)
        self.assertEqual(struct.unpack_from('<Q', result, 176)[0], 0xf0000000)
        self.assertEqual(struct.unpack_from('<Q', result, 640)[0], 0xf0012345)
        expected = bytearray(untouched)
        expected[176:184] = result[176:184]
        expected[640:648] = result[640:648]
        self.assertEqual(result, bytes(expected))

    def test_refuses_unsupported_relocations(self):
        data = sample_image()
        struct.pack_into('<H', data, 776, 0x3080)
        with self.assertRaises(ValueError):
            module.rebase_pe64(data)

    def test_refuses_invalid_relocation_target(self):
        data = sample_image()
        struct.pack_into('<H', data, 776, 0xAFFF)
        with self.assertRaises(ValueError):
            module.rebase_pe64(data)

    def test_refuses_truncated_table(self):
        data = sample_image()
        struct.pack_into('<I', data, 772, 14)
        with self.assertRaises(ValueError):
            module.rebase_pe64(data)

    def test_refuses_signed_image(self):
        data = sample_image()
        struct.pack_into('<I', data, 152 + 112 + 4 * 8 + 4, 16)
        with self.assertRaises(ValueError):
            module.rebase_pe64(data)


if __name__ == '__main__':
    unittest.main()
