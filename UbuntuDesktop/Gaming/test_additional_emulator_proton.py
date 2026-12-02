import importlib.util
from pathlib import Path
import shlex
import unittest

spec = importlib.util.spec_from_file_location('proton_setup', Path(__file__).with_name('setup-additional-emulator-proton.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ProtonTests(unittest.TestCase):
    def test_mapping_preserves_every_existing_character(self):
        source = '"Steam" { "CompatToolMapping" { "42" { "name" "other" } } "other" "value" }'
        result = module.add_compatibility(source, '123', 'proton_11')
        self.assertIn('"123"', result)
        self.assertTrue(result.endswith(source[source.index('{', source.index('CompatToolMapping')) + 1:]))

    def test_existing_mapping_refused(self):
        with self.assertRaises(ValueError):
            module.add_compatibility('"CompatToolMapping" { "123" { "name" "other" } }', '123', 'proton_11')

    def test_invalid_mapping_refused(self):
        with self.assertRaises(ValueError):
            module.add_compatibility('"CompatToolMapping" {', '123', 'proton_11')

    def test_windows_game_path_and_steam_input_identity_retained(self):
        result = module.launch_options('env -u DRI_PRIME %command% -f -g "/home/gaming/roms/example file.bin"', Path('/home/gaming/private prefix'))
        args = shlex.split(result)
        self.assertEqual(args[-1], 'Z:/home/gaming/roms/example file.bin')
        self.assertIn('%command%', args)
        self.assertNotIn("'%command%'", result)
        self.assertIn('PROTON_ENABLE_WAYLAND=0', args)
        self.assertIn('STEAM_COMPAT_DATA_PATH=/home/gaming/private prefix', args)

    def test_unknown_arguments_refused(self):
        with self.assertRaises(ValueError):
            module.launch_options('something else', Path('/prefix'))

    def test_plain_native_shortcut_arguments_supported(self):
        result = module.launch_options('-f -g "/home/gaming/roms/example.bin"', Path('/prefix'))
        self.assertEqual(shlex.split(result)[-1], 'Z:/home/gaming/roms/example.bin')


if __name__ == '__main__':
    unittest.main()
