import importlib.util
import pathlib
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('roaming', pathlib.Path(__file__).with_name('deck-wifi-roaming.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class PolicyTest(unittest.TestCase):
    def test_reply_socket_is_shared(self):
        with patch.object(m.subprocess, 'check_output', return_value='OK\n') as call:
            self.assertEqual(m.run('wpa_cli', '-i', 'wlan0', 'status'), 'OK')
            self.assertEqual(call.call_args.args[0],
                             ('wpa_cli', '-s', '/run', '-i', 'wlan0', 'status'))

    def test_other_profile_untouched(self):
        with patch.object(m, 'run', return_value='other') as run:
            self.assertIn('Skipped', m.apply())
            self.assertEqual(run.call_count, 1)

    def test_already_applied_not_reset(self):
        with patch.object(m, 'run', side_effect=[m.PROFILE, 'wpa_state=COMPLETED\nssid='+m.SSID+'\nid=2', m.POLICY]) as run:
            with patch.object(m, 'STATE', pathlib.Path('/nonexistent/unused')):
                self.assertIn('Verified', m.apply())
            self.assertEqual(run.call_count, 3)

    def test_apply_and_restore(self):
        with tempfile.TemporaryDirectory() as d, patch.object(m, 'STATE', pathlib.Path(d)/'state'):
            status = 'wpa_state=COMPLETED\nssid='+m.SSID+'\nid=2'
            original = '"simple:30:-65:300"'
            with patch.object(m, 'run', side_effect=[m.PROFILE,status,original,'OK',m.POLICY]):
                self.assertIn('Applied', m.apply())
            with patch.object(m, 'run', side_effect=[m.PROFILE,status,m.POLICY,'OK',original]):
                self.assertIn('Restored', m.apply(True))


if __name__ == '__main__':
    unittest.main()
