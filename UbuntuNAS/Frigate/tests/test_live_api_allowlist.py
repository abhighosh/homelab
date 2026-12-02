"""Protect browser live playback without exposing go2rtc administration APIs."""
from pathlib import Path
import unittest
import yaml


ROOT = Path(__file__).resolve().parents[1]


class LiveApiPolicyTests(unittest.TestCase):
    def test_browser_websocket_is_allowed_but_admin_apis_are_not(self):
        config = yaml.safe_load((ROOT / 'config/config.yml').read_text())
        self.assertEqual(set(config['go2rtc']['api']['allow_paths']),
                         {'/api/streams', '/api/webrtc', '/api/ws'})

    def test_kiosk_proxy_remains_narrow_and_authenticated(self):
        proxy = (ROOT / 'go2rtc-kiosk/nginx.conf').read_text()
        self.assertIn('auth_basic_user_file /run/secrets/go2rtc_api_htpasswd;', proxy)
        self.assertIn('location = /api/streams', proxy)
        self.assertIn('location = /api/webrtc', proxy)
        self.assertNotIn('location = /api/ws', proxy)
        self.assertIn('return 404;', proxy)


if __name__ == '__main__':
    unittest.main()
