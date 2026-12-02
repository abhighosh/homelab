import importlib.util
import io
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


class RecentMusicTests(unittest.IsolatedAsyncioTestCase):
    async def test_all_recent_items_are_requested_and_duplicates_removed(self):
        calls = []
        items = [{'name': f'Playlist {n}', 'uri': f'spotify://playlist/{n}',
                  'provider': 'spotify', 'media_type': 'playlist'}
                 for n in range(8)]
        items.append(dict(items[0]))

        class FakeClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                pass

            async def send_command(self, command, **kwargs):
                calls.append((command, kwargs))
                if command == 'auth/users':
                    return [{'user_id': 'echo-user', 'username': 'Echo Panels'},
                            {'user_id': 'other-user', 'username': 'Other'}]
                if command == 'music/recently_played_items':
                    return items
                if command == 'player_queues/all':
                    return [{'queue_id': 'kitchen', 'is_dynamic': True},
                            {'queue_id': 'echo', 'is_dynamic': False}]
                raise AssertionError(command)

        dependency = types.ModuleType('music_assistant_client')
        dependency.MusicAssistantClient = FakeClient
        spec = importlib.util.spec_from_file_location(
            'echo_recent_music', Path(__file__).parents[1] / 'packages/echo_recent_music.py')
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'music_assistant_client': dependency}):
            spec.loader.exec_module(module)
        config = {'data': {'entries': [{'domain': 'music_assistant',
                                      'data': {'url': 'http://example.invalid', 'token': 'dummy'}}]}}
        with patch('builtins.open', return_value=io.StringIO(json.dumps(config))):
            result = await module.read_history()
        args = next(args for name, args in calls if name == 'music/recently_played_items')
        self.assertEqual(args['limit'], 0)
        self.assertEqual(args['userid'], 'echo-user')
        self.assertEqual(args['media_types'], ['album', 'playlist', 'radio'])
        self.assertTrue(args['user_initiated_only'])
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['queues'], {'kitchen': {'is_dynamic': True, 'autoplay_enabled': None, 'mix_seed': ''},
                                           'echo': {'is_dynamic': False, 'autoplay_enabled': None, 'mix_seed': ''}})
        self.assertEqual(module.queue_mix_seed({'sources':[{'media_type':'playlist','uri':'spotify://playlist/test'}]}), 'spotify://playlist/test')
        self.assertEqual(module.queue_mix_seed({'current_item':{'media_item':{'media_type':'radio'}}, 'sources':[{'media_type':'playlist','uri':'old'}]}), '')
        self.assertEqual(module.queue_mix_seed({'current_item':{'media_item':{'media_type':'track','uri':'spotify://track/test'}}}), 'spotify://track/test')
        self.assertEqual(len(result['items']), 8)
        self.assertEqual([item['name'] for item in result['items']],
                         [f'Playlist {n}' for n in range(8)])
        self.assertEqual([item['label'] for item in result['items']],
                         [f'Playlist {n}' for n in range(8)])
        examples = [
            {'name': 'Jazz', 'type': 'album', 'uri': 'a'},
            {'name': 'Jazz', 'type': 'playlist', 'uri': 'b'},
            {'name': 'Mix', 'type': 'playlist', 'uri': 'c'},
            {'name': 'Mix', 'type': 'playlist', 'uri': 'd'},
            {'name': 'X' * 400, 'type': 'playlist', 'uri': 'e'},
            {'name': 'Choose recent music…', 'type': 'playlist', 'uri': 'f'},
            {'name': ' Soundtracks ', 'type': 'playlist', 'uri': 'g'},
            {'name': 'Soundtracks', 'type': 'album', 'uri': 'h'},
            {'name': '  ', 'type': 'playlist', 'uri': 'i'},
        ]
        labelled = module.add_labels(examples)
        labels = {item['uri']: item['label'] for item in labelled}
        self.assertEqual(labels['a'], 'Jazz (Album)')
        self.assertEqual(labels['b'], 'Jazz (Playlist)')
        self.assertEqual(labels['g'], 'Soundtracks (Playlist)')
        self.assertEqual(labels['h'], 'Soundtracks (Album)')
        self.assertEqual(labels['i'], 'Untitled')
        self.assertTrue(all(label == label.strip() for label in labels.values()))
        self.assertEqual(len(set(labels.values())), len(examples))
        self.assertTrue(all(len(label) <= 255 for label in labels.values()))
        self.assertNotIn('Choose recent music…', labels.values())
        self.assertEqual(labels, {item['uri']: item['label']
                                 for item in module.add_labels(list(reversed(examples)))})


if __name__ == '__main__':
    unittest.main()
