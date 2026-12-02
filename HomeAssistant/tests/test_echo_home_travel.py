"""Travel configuration remains shared, editable, credential-free and idle if blank."""
import json
from pathlib import Path
import unittest

import yaml

ROOT = Path(__file__).parents[1]


class HomeTravelTests(unittest.TestCase):
    def test_native_routing_and_restorable_destination_helpers(self):
        package = yaml.safe_load((ROOT / 'packages/echo_home_travel.yaml').read_text())
        self.assertEqual(package['echo_home_travel']['provider'], 'tomtom')
        self.assertEqual(len(package['input_text']), 5)
        self.assertIn('echo_travel_origin', package['input_text'])
        for helper in package['input_text'].values():
            self.assertNotIn('initial', helper)
        block = package['template'][0]
        repeat = block['actions'][1]['repeat']
        self.assertEqual(repeat['for_each'], ['1', '2'])
        branch = repeat['sequence'][1]['if'][0]['value_template']
        self.assertIn("destination not in ['', 'unknown', 'unavailable']", branch)
        actions = repeat['sequence'][1]['then']
        self.assertEqual(actions[0]['action'], 'echo_home_travel.get_travel_times')
        implementation = (ROOT / 'custom_components/echo_home_travel/__init__.py').read_text()
        self.assertIn("'waze_travel_time', 'get_travel_times'", implementation)
        self.assertIn("'origin': origin", implementation)
        self.assertIn("hass.states.get('input_text.echo_travel_origin')", implementation)
        self.assertIn("'realtime': True", implementation)
        self.assertIn("'destination': resolved['coordinates']", implementation)
        self.assertEqual(len(block['sensor']), 2)
        manifest = json.loads((ROOT / 'custom_components/echo_home_travel/manifest.json').read_text())
        self.assertEqual(manifest['dependencies'], ['waze_travel_time'])
        self.assertNotIn('requirements', manifest)

    def test_addresses_excluded_from_history(self):
        package = yaml.safe_load((ROOT / 'packages/echo_home_travel.yaml').read_text())
        excluded = package['recorder']['exclude']['entities']
        self.assertIn('input_text.echo_travel_origin', excluded)
        for slot in (1, 2):
            self.assertIn(f'input_text.echo_travel_{slot}_address', excluded)


if __name__ == '__main__':
    unittest.main()
