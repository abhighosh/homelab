import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('launchers', Path(__file__).with_name('setup-steam-launchers.py'))
launchers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launchers)


class LauncherTests(unittest.TestCase):
    def test_menu_and_actions(self):
        text = '[Desktop Entry]\nExec=/usr/games/steam %U\nPrefersNonDefaultGPU=true\nX-KDE-RunOnDiscreteGpu=true\n[Desktop Action BigPicture]\nExec=/usr/games/steam steam://open/bigpicture\n'
        result = launchers.update_launcher(text)
        self.assertIn('Exec=/usr/local/bin/steam-extest -pipewire %U', result)
        self.assertIn('Exec=/usr/local/bin/steam-extest -pipewire steam://open/bigpicture', result)
        self.assertIn('PrefersNonDefaultGPU=false', result)
        self.assertIn('X-KDE-RunOnDiscreteGpu=false', result)

    def test_idempotent_and_preserves_args(self):
        text = '[Desktop Entry]\nExec=/usr/local/bin/steam-extest -gamepadui -pipewire\n'
        self.assertEqual(launchers.update_launcher(text), text)

    def test_unknown_exec_rejected(self):
        with self.assertRaises(ValueError):
            launchers.update_launcher('[Desktop Entry]\nExec=/other/app\n')


if __name__ == '__main__':
    unittest.main()
