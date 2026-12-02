import copy
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

from jinja2 import Environment
import yaml

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location('jukebox_autoplay', ROOT / 'packages/echo_jukebox.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class AutoplayTests(unittest.IsolatedAsyncioTestCase):
    async def invoke(self, queue):
        calls = []
        class Client:
            async def send_command(self, command, **kwargs):
                calls.append((command, kwargs))
                if command == 'player_queues/all':
                    return [copy.deepcopy(queue)]
                if command == 'player_queues/autoplay':
                    queue['autoplay_enabled'] = kwargs['autoplay_enabled']
                    return
                raise AssertionError('Unexpected playback mutation: ' + command)
        with patch.dict(sys.modules, {'music_assistant_client': types.SimpleNamespace(MusicAssistantClient=object)}), \
             patch.object(sys, 'path', [str(ROOT / 'packages')] + sys.path):
            result = await module.toggle_autoplay(Client(), 'kitchen')
        return result, calls

    def queue(self, enabled=False):
        return {'queue_id': 'kitchen', 'autoplay_enabled': enabled, 'is_dynamic': False,
                'sources': [{'media_type': 'playlist', 'uri': 'library://playlist/1'}],
                'state': 'playing', 'elapsed_time': 82, 'current_index': 3,
                'items': 30, 'shuffle_enabled': True}

    async def test_on_and_off_preserve_track_queue_and_shuffle(self):
        for enabled in (False, True):
            queue = self.queue(enabled)
            before = copy.deepcopy(queue)
            result, calls = await self.invoke(queue)
            self.assertTrue(result['ok'])
            self.assertEqual(queue, before | {'autoplay_enabled': not enabled})
            self.assertEqual([c for c, _ in calls],
                             ['player_queues/all', 'player_queues/autoplay', 'player_queues/all'])
            self.assertEqual(calls[1][1], {'queue_id': 'kitchen', 'autoplay_enabled': not enabled})

    async def test_dynamic_mix_is_not_silently_replaced(self):
        queue = self.queue() | {'is_dynamic': True}
        with self.assertRaisesRegex(ValueError, 'Play selection'):
            await self.invoke(queue)

    async def test_radio_and_missing_state_fail_closed(self):
        for extra in ({'sources': [{'media_type': 'radio'}]}, {'autoplay_enabled': None}):
            with self.assertRaises(ValueError):
                await self.invoke(self.queue() | extra)

    def test_autoplay_indicator_is_not_dynamic_mix_indicator(self):
        config = yaml.safe_load((ROOT / 'packages/echo_media_selector.yaml').read_text())
        sensors = config['template'][0]['binary_sensor']
        active = next(s['state'] for s in sensors if s['name'] == 'Echo autoplay active')
        available = next(s['state'] for s in sensors if s['name'] == 'Echo autoplay available')
        for dynamic, enabled, expected_available in ((False, False, True), (False, True, True),
                                                    (True, False, False), (True, True, False)):
            queue = {'mix_seed': 'library://playlist/1', 'is_dynamic': dynamic,
                     'autoplay_enabled': enabled}
            kwargs = {'states': lambda e: 'Kitchen',
                      'state_attr': lambda e, a: {'queue': queue} if a == 'queues' else 'queue'}
            self.assertEqual(Environment().from_string(active).render(**kwargs).strip(), str(enabled))
            self.assertEqual(Environment().from_string(available).render(**kwargs).strip(), str(expected_available))


if __name__ == '__main__':
    unittest.main()
