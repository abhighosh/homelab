"""Keep reusable native settings separate from device identity and guest policy."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'packages'))
from echo_fleet_provision import shared_settings


class FleetProvisionTests(unittest.TestCase):
    def test_only_shared_profile_settings_are_copied(self):
        definitions = [
            {'key': 'device.name', 'category': 'Device', 'perDevice': True},
            {'key': 'sendspin.client_id', 'category': 'Sendspin', 'perDevice': True},
            {'key': 'voice.enabled', 'category': 'Voice Satellite'},
            {'key': 'camera.config', 'category': 'Cameras', 'secret': True},
            {'key': 'ha.token', 'category': 'Home Assistant', 'secret': True},
            {'key': 'sendspin.ma_token', 'category': 'Sendspin', 'secret': True},
            {'key': 'screensaver.mode', 'category': 'Screensaver'},
        ]
        source = {d['key']: 'test-value' for d in definitions}
        profile = {'categories': ['Device', 'Sendspin', 'Voice Satellite', 'Cameras', 'Screensaver'],
                   'excluded': ['voice.enabled', 'camera.config'], 'credentials': ['ha.token']}
        self.assertEqual(shared_settings(definitions, source, profile),
                         {'ha.token': 'test-value', 'screensaver.mode': 'test-value'})

    def test_missing_new_version_definition_does_not_invent_a_value(self):
        self.assertEqual(shared_settings([{'key':'new.setting','category':'Screensaver'}], {},
            {'categories':['Screensaver']}), {})


if __name__ == '__main__':
    unittest.main()
