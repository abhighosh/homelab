import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    'echo_guest_controller', Path(__file__).parents[1] / 'packages/echo_guest_controller.py')
controller = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controller)


class GuestControllerTests(unittest.TestCase):
    def setUp(self):
        self.patch = controller.guest_settings(
            {'ha.url': 'http://homeassistant:8123'}, 'test-guest-token', 'echo-guest-show-1')

    def test_protected_guest_surface(self):
        self.assertTrue(self.patch['kiosk.enabled'])
        self.assertFalse(self.patch['voice.enabled'])
        self.assertFalse(self.patch['kiosk.allow_camera'])
        self.assertFalse(self.patch['kiosk.allow_music_library'])
        self.assertFalse(self.patch['kiosk.allow_apps'])
        self.assertFalse(self.patch['kiosk.allow_ha_kiosk'])

    def test_identity_and_ha_credentials_preserved(self):
        self.assertNotIn('ha.token', self.patch)
        self.assertNotIn('sendspin.client_id', self.patch)
        self.assertNotIn('device.name', self.patch)
        self.assertNotIn('kiosk.pin', self.patch)
        self.assertEqual(self.patch['sendspin.player_source'], '')
        self.assertFalse(self.patch['sendspin.speaker_pill'])

    def test_guest_start_path(self):
        self.assertEqual(self.patch['browser.start_url'],
                         'http://homeassistant:8123/echo-guest-show-1/home')

    def test_pin_free_exit_does_not_block_mode_changes(self):
        import inspect
        self.assertNotIn("definitions['kiosk.pin']", inspect.getsource(controller.transition))
        source=(Path(__file__).parents[1]/'packages/echo_fleet_provision.py').read_text()
        self.assertIn("'kiosk.pin': ''", source)

    def test_voice_disabled_for_every_guest_dashboard(self):
        for number in range(1, 7):
            settings = controller.guest_settings(
                {'ha.url': 'http://homeassistant:8123'}, 'guest-token', f'echo-guest-show-{number}')
            self.assertIs(settings['voice.enabled'], False)

    def test_accept_isolated_fleet(self):
        import json
        controller.validate_fleet({'fleet.profiles': {'value': json.dumps([
            {'excluded': list(self.patch), 'credentials': [], 'dashboard': False}
        ])}}, self.patch)

    def test_reject_shared_keys(self):
        with self.assertRaises(ValueError):
            controller.validate_fleet({'fleet.profiles': {'value': '[{"excluded": []}]'}}, self.patch)

    def test_reject_shared_token_even_with_exclusions(self):
        import json
        with self.assertRaises(ValueError):
            controller.validate_fleet({'fleet.profiles': {'value': json.dumps([
                {'excluded': list(self.patch), 'credentials': ['sendspin.ma_token']}
            ])}}, self.patch)


class StopPlaybackTests(unittest.IsolatedAsyncioTestCase):
    async def run_stop(self, states, native=None):
        calls, statuses = [], []
        async def ha(path, data=None):
            calls.append((path, data))
            if data is None:
                return {'state': states.pop(0) if len(states) > 1 else states[0]}
            return []
        async def status(value): statuses.append(value)
        async def sleep(seconds): pass
        async def native_status(): return native
        await controller.stop_echo_playback(ha, 'media_player.echo_show_1', status, sleep,
                                           native_status=native_status)
        return calls, statuses

    async def test_idle_player_is_not_interrupted(self):
        calls, statuses = await self.run_stop(['idle'])
        self.assertEqual(len(calls), 1)
        self.assertFalse(statuses)

    async def test_playing_echo_stopped_and_confirmed(self):
        calls, statuses = await self.run_stop(['playing', 'playing', 'idle'])
        writes = [(path, data) for path, data in calls if data is not None]
        self.assertEqual(writes, [('/api/services/media_player/media_stop',
                                  {'entity_id': 'media_player.echo_show_1'})])
        self.assertEqual(statuses, ['Stopping playback…'])

    async def test_paused_echo_is_stopped(self):
        calls, _ = await self.run_stop(['paused', 'idle'])
        self.assertEqual(sum(data is not None for _, data in calls), 1)

    async def test_stop_timeout_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'mode was not changed'):
            await self.run_stop(['playing'])

    async def test_unavailable_fails_without_command(self):
        with self.assertRaisesRegex(ValueError, 'playback is unavailable'):
            await self.run_stop(['unavailable'])

    async def test_followed_speaker_does_not_block_or_get_stopped(self):
        calls, statuses = await self.run_stop(['unavailable'], {
            'remotePlayer': 'Kitchen', 'running': False,
            'connected': False, 'playing': True})
        self.assertEqual(len(calls), 1)
        self.assertFalse(statuses)

    async def test_unavailable_local_receiver_still_fails_closed(self):
        for native in ({'running': False, 'connected': False},
                       {'remotePlayer': 'Kitchen', 'running': True, 'connected': False},
                       {'remotePlayer': 'Kitchen', 'running': False, 'connected': True},
                       {'remotePlayer': 'Kitchen', 'running': False},
                       {'remotePlayer': 'Kitchen', 'running': 0, 'connected': False}):
            with self.subTest(native=native), self.assertRaisesRegex(ValueError, 'mode was not changed'):
                await self.run_stop(['unavailable'], native)


if __name__ == '__main__':
    unittest.main()
