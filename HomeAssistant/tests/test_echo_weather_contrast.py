import importlib.util
from pathlib import Path
import unittest
import base64
import json
import types
from unittest.mock import patch
from datetime import datetime
import yaml

spec = importlib.util.spec_from_file_location('contrast', Path(__file__).parents[1] /
                                            'packages/echo_weather_contrast.py')
contrast = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contrast)


class ContrastTests(unittest.TestCase):
    def test_snapshot_round_trip(self):
        states = {'sun.sun': {'state': 'below_horizon', 'attributes': {}}}
        encoded = base64.b64encode(json.dumps(states).encode()).decode()
        self.assertEqual(contrast.state_snapshot(encoded), states)

    def test_does_not_read_private_ha_authentication_storage(self):
        source = Path(contrast.__file__).read_text()
        self.assertNotIn('/.storage/auth', source)
        self.assertNotIn('/auth/token', source)

    def test_native_schedule_keeps_clock_widgets_light_after_sunrise(self):
        settings = {'screensaver.mode': 'weather_mood', 'screensaver.schedule_enabled': True,
                    'screensaver.schedule': '[{"at":"09:00","mode":"weather_mood"},{"at":"18:00","mode":"clock"}]'}
        for hour, minute, expected in [(0,0,'clock'),(6,15,'clock'),(8,59,'clock'),
                                      (9,0,'weather_mood'),(17,59,'weather_mood'),(18,0,'clock')]:
            self.assertEqual(contrast.effective_screensaver_mode(settings,datetime(2026,10,24,hour,minute)),expected)
        settings['screensaver.schedule_enabled'] = False
        self.assertEqual(contrast.effective_screensaver_mode(settings,datetime(2026,10,24,6,15)),'weather_mood')

    def test_cloudy_dusk_and_dawn_follow_base_scene_not_twilight_tint(self):
        for elevation in (-.9, -2, -4, -5.99, -6, -10):
            self.assertEqual(contrast.clock_colour('cloudy', 'below_horizon', elevation), contrast.LIGHT)
        for elevation in (-.5, 0, 1, 4, 20):
            self.assertEqual(contrast.clock_colour('cloudy', 'above_horizon', elevation), contrast.DARK)

    def test_all_pale_scenes_and_other_weather(self):
        for condition in contrast.PALE_CONDITIONS:
            self.assertEqual(contrast.clock_colour(condition, 'above_horizon', 20), contrast.DARK)
            self.assertEqual(contrast.clock_colour(condition, 'below_horizon', -1), contrast.LIGHT)
        for condition in ('rainy', 'sunny', 'partlycloudy', 'pouring', 'clear-night'):
            self.assertEqual(contrast.clock_colour(condition, 'above_horizon', 20), contrast.LIGHT)

    def test_missing_or_stale_elevation_does_not_override_valid_sun_state(self):
        for elevation in (None, 'invalid', float('nan'), 50):
            self.assertEqual(contrast.clock_colour('cloudy', 'below_horizon', elevation), contrast.LIGHT)
        self.assertEqual(contrast.clock_colour('cloudy', 'above_horizon', None), contrast.DARK)
        for elevation in (None, 'invalid', -1, float('nan'), float('inf'), 91):
            self.assertEqual(contrast.clock_colour('cloudy', 'unavailable', elevation), contrast.LIGHT)
        self.assertEqual(contrast.clock_colour('cloudy', 'unavailable', 20), contrast.DARK)

    def test_sun_state_triggers_not_minus_six_thresholds(self):
        config = yaml.safe_load((Path(__file__).parents[1] / 'packages/echo_weather_contrast.yaml').read_text())
        triggers = config['automation'][0]['triggers']
        solar = [t for t in triggers if t.get('entity_id') == 'sun.sun']
        self.assertEqual(solar, [{'trigger': 'state', 'entity_id': 'sun.sun',
                                  'to': ['above_horizon', 'below_horizon']}])

    def test_widgets_keep_their_local_entities(self):
        original = [{'type': 'entity', 'config': {'entity': 'sensor.echo_show_2_music', 'color': 'old'}}]
        updated = contrast.recolour_widgets(original, contrast.LIGHT)
        self.assertEqual(updated[0]['config']['entity'], 'sensor.echo_show_2_music')
        self.assertEqual(updated[0]['config']['color'], contrast.LIGHT)
        self.assertEqual(original[0]['config']['color'], 'old')


class OfflineTests(unittest.IsolatedAsyncioTestCase):
    async def run_with_leader_error(self, error_type):
        class ClientError(Exception):
            pass

        class ConnectionError(ClientError):
            pass

        class ResponseError(ClientError):
            pass

        error = {'connection': ConnectionError, 'response': ResponseError}[error_type]

        class Request:
            async def __aenter__(self):
                raise error('test failure')

            async def __aexit__(self, *args):
                pass

        class Session:
            def __init__(self, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                pass

            def request(self, *args, **kwargs):
                return Request()

        module = types.SimpleNamespace(ClientSession=Session, ClientTimeout=lambda **kw: kw,
                                       ClientError=ClientError, ClientConnectionError=ConnectionError)
        registry = {'echo_show_1': {'admin_sensor': 'sensor.test_remote_admin',
                                   'last_url': 'http://offline:2324', 'token': 'test'}}
        with patch.dict('sys.modules', {'aiohttp': module}), \
                patch.object(contrast.Path, 'read_text', return_value=json.dumps(registry)):
            await contrast.main({})

    async def test_offline_leader_defers_without_failing(self):
        await self.run_with_leader_error('connection')

    async def test_http_errors_are_not_silently_treated_as_offline(self):
        with self.assertRaisesRegex(Exception, 'test failure'):
            await self.run_with_leader_error('response')


if __name__ == '__main__':
    unittest.main()
