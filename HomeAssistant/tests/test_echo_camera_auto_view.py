import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('auto_camera', Path(__file__).parents[1] / 'packages/echo_camera_auto_view.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class CameraViewSafetyTests(unittest.TestCase):
    def setUp(self):
        self.state = dict(intercomShown=False, nowPlayingShown=False,
                          cameraView={'active': False, 'viewId': None})

    def test_open_idle_dashboard(self):
        self.assertTrue(module.safe_to_open(self.state, 'on'))

    def test_sleep_and_unknown_screen_state_block_camera(self):
        for screen in ('off', 'unknown', 'unavailable', None):
            self.assertFalse(module.safe_to_open(self.state, screen))

    def test_normal_screensaver_on_awake_screen_can_show_camera(self):
        self.assertTrue(module.safe_to_open(self.state | {'screensaverActive': True}, 'on'))

    def test_missing_state_fails_closed(self):
        self.assertFalse(module.safe_to_open({}))

    def test_intercom_player_manual_camera_protected(self):
        for change in ({'intercomShown': True}, {'nowPlayingShown': True},
                       {'cameraView': {'active': True, 'viewId': 'manual'}}):
            self.assertFalse(module.safe_to_open(self.state | change, 'on'))

    def test_only_owned_camera_can_close(self):
        state = self.state | {'cameraView': {'active': True, 'viewId': 'ours'}}
        self.assertTrue(module.owns_view(state, 'ours'))
        self.assertFalse(module.owns_view(state, 'other'))
        self.assertFalse(module.owns_view(state | {'intercomShown': True}, 'ours'))

    def test_cooldown_and_duplicates(self):
        saved = {'snug': {'time': 1000, 'event': 'a'}}
        self.assertFalse(module.cooldown_allows(saved, 'snug', 'b', 1100))
        self.assertFalse(module.cooldown_allows(saved, 'snug', 'a', 1500))
        self.assertTrue(module.cooldown_allows(saved, 'snug', 'b', 1120))
        self.assertTrue(module.cooldown_allows(saved, 'nest', 'b', 1100))


class SilentViewTests(unittest.IsolatedAsyncioTestCase):
    async def test_silent_view_keeps_manual_source_untouched_and_reuses_view(self):
        config = {'views': [{'id': module.CAMERAS['snug'], 'name': 'Snug',
                             'cameraIds': ['manual']}],
                  'cameras': [{'id': 'manual', 'serverId': 'server',
                               'streamName': 'echo_snug.mp4'}]}
        writes = []

        async def api(path, data):
            if path.endswith('cameraGetConfig'):
                return config
            writes.append((path, data))
            item = data | {'id': 'silent-source' if path.endswith('cameraPutSource') else 'silent-view'}
            config['cameras' if path.endswith('cameraPutSource') else 'views'].append(item)
            return item

        self.assertEqual(await module.silent_view(api, 'snug'), 'silent-view')
        self.assertEqual(await module.silent_view(api, 'snug'), 'silent-view')
        self.assertEqual(len(writes), 2)
        self.assertEqual(config['cameras'][0]['streamName'], 'echo_snug.mp4')
        self.assertEqual(config['cameras'][1]['streamName'], 'echo_silent_snug')


if __name__ == '__main__':
    unittest.main()
