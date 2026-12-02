import importlib.util
from pathlib import Path
import unittest
import yaml

spec = importlib.util.spec_from_file_location(
    'guest_wifi_qr', Path(__file__).parents[1] / 'packages/guest_wifi_qr.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class WifiPayloadTests(unittest.TestCase):
    def test_shared_layout_uses_square_qr_and_expanding_information_column(self):
        path=Path(__file__).parents[1]/'dashboards/guest-wifi-view.yaml'
        config=yaml.safe_load(path.read_text())
        ready=config['sections'][0]['cards'][0]
        self.assertEqual(ready['grid_options'],{'columns':24,'rows':5})
        grid=ready['card']
        self.assertIn('minmax(0, 1fr)',grid['card_mod']['style'])
        self.assertEqual(grid['cards'][0]['aspect_ratio'],'1:1')
        self.assertIn('padding: 24px',grid['cards'][0]['card_mod']['style'])
        self.assertEqual(grid['cards'][1]['type'],'vertical-stack')

    def test_standard_network(self):
        self.assertEqual(module.wifi_payload('Guest WiFi', 'example-pass'),
                         'WIFI:T:WPA;S:Guest WiFi;P:example-pass;;')

    def test_escapes_format_delimiters(self):
        self.assertEqual(module.wifi_payload('Guest;P:other', 'pass\\word,"'),
                         'WIFI:T:WPA;S:Guest\\;P\\:other;P:pass\\\\word\\,\\";;')

    def test_ssid_limit_is_bytes_not_characters(self):
        module.wifi_payload('é' * 16, 'example-pass')
        with self.assertRaises(ValueError):
            module.wifi_payload('é' * 17, 'example-pass')

    def test_blank_and_invalid_settings(self):
        for ssid, password in [('', 'example-pass'), ('Guest', ''),
                               ('Guest', 'short'), ('Guest', 'x' * 64),
                               ('Guest', 'nonascii-é'), ('Guest\n', 'example-pass')]:
            with self.subTest(ssid=ssid, password=password):
                with self.assertRaises(ValueError):
                    module.wifi_payload(ssid, password)


if __name__ == '__main__':
    unittest.main()
