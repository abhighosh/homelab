import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('compat', Path(__file__).with_name('steamlink-library-compat.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def library(flags=7, arch=62):
    data = bytearray(120)
    data[:7] = b'\x7fELF\x02\x01\x01'
    struct.pack_into('<HH', data, 16, 3, arch)
    struct.pack_into('<Q', data, 32, 64)
    struct.pack_into('<HH', data, 54, 56, 1)
    struct.pack_into('<II', data, 64, 0x6474e551, flags)
    return bytes(data)


class LibraryTest(unittest.TestCase):
    def test_only_exec_flag_changes(self):
        data = library()
        patched, required = m.clear_execstack(data)
        self.assertTrue(required)
        self.assertEqual([i for i, pair in enumerate(zip(data, patched)) if pair[0] != pair[1]], [68])
        self.assertEqual(patched[68], 6)

    def test_fixed_library_unchanged(self):
        data = library(6)
        self.assertEqual(m.clear_execstack(data), (data, False))

    def test_wrong_architecture_rejected(self):
        with self.assertRaises(ValueError):
            m.clear_execstack(library(arch=183))

    def test_missing_stack_rejected(self):
        data = bytearray(library())
        struct.pack_into('<I', data, 64, 1)
        with self.assertRaises(ValueError):
            m.clear_execstack(data)

    def test_bad_headers_rejected(self):
        for data in (b'', library()[:70], b'not ELF'+bytes(120), library(flags=5)):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                m.clear_execstack(data)

    def test_environment_parser(self):
        self.assertEqual(m.setting('[Environment]\nLD_LIBRARY_PATH=/app/lib\n'), '/app/lib')
        self.assertIsNone(m.setting(''))

    def test_update_refresh_and_upstream_fix_retirement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/'app/files/lib/libsteamwebrtc.so'
            source.parent.mkdir(parents=True)
            source.write_bytes(library())
            base = root/'private'
            current = None
            changes = []

            def run(*args):
                nonlocal current
                if '--show-metadata' in args:
                    return '[Environment]\nLD_LIBRARY_PATH=/app/lib\n'
                if '--show-location' in args:
                    return str(root/'app')
                if '--show' in args:
                    return ('[Environment]\nLD_LIBRARY_PATH='+current+'\n') if current else ''
                current = next(a.split('=', 2)[2] for a in args if a.startswith('--env='))
                changes.append(current)
                return ''

            with patch.object(m, 'BASE', base), patch.object(m, 'LIB', base/'libsteamwebrtc.so'), \
                    patch.object(m, 'STATE', base/'state.json'), patch.object(m, 'run', side_effect=run):
                self.assertIn('Prepared', m.ensure())
                self.assertEqual(source.read_bytes(), library())
                self.assertIn('Verified', m.ensure())
                self.assertEqual(len(changes), 1)
                # A new deployment must replace the private copy, not keep the old ABI.
                source.write_bytes(library()+b'new version')
                self.assertIn('Prepared', m.ensure())
                self.assertTrue(m.LIB.read_bytes().endswith(b'new version'))
                source.write_bytes(library(flags=6))
                self.assertIn('already fixed', m.ensure())
                self.assertEqual(current, '/app/lib')
                self.assertFalse(m.LIB.exists())
                # Reinstall then simulate upstream replacing WebRTC with another solution.
                source.write_bytes(library())
                m.ensure()
                source.unlink()
                self.assertIn('removed', m.ensure())
                self.assertEqual(current, '/app/lib')
                self.assertFalse(m.LIB.exists())


if __name__ == '__main__':
    unittest.main()
