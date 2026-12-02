import importlib.util
from pathlib import Path
import unittest
import json
import sys
import types
from unittest.mock import patch, mock_open

spec = importlib.util.spec_from_file_location('jukebox', Path(__file__).parents[1] / 'packages/echo_jukebox.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class JukeboxTests(unittest.TestCase):
    def test_no_arbitrary_urls_or_mix_uris(self):
        for uri in ('https://track/test', 'file://track/test', 'rtsp://track/test',
                    'radio_playlist://playlist/library://playlist/1', '',
                    'library://artist/1', 'library://track/'):
            self.assertFalse(module.valid_uri(uri), uri)
        for uri in ('library://track/1', 'spotify-instance://playlist/abc', 'radio-browser://radio/id'):
            self.assertTrue(module.valid_uri(uri), uri)

    def test_titles_and_artist_labels(self):
        result = module.result_item({'name': ' Song ', 'uri': 'library://track/1',
                                    'media_type': 'track', 'artists': [{'name': 'Artist'}]})
        self.assertEqual(result['name'], 'Song')
        self.assertEqual(result['artist'], 'Artist')

    def test_queue_confirmation_does_not_accept_old_order(self):
        snapshot = {'items': [{'id': 'now', 'current': True},
                              {'id': 'a', 'current': False}, {'id': 'b', 'current': False}]}
        self.assertFalse(module.queue_change_visible(snapshot, 'play_next', {'item_id': 'b'}))
        self.assertFalse(module.queue_change_visible(snapshot, 'remove', {'item_id': 'b'}))
        self.assertFalse(module.queue_change_visible(snapshot, 'move',
                         {'item_id': 'b', 'neighbour_id': 'a', 'direction': -1}))
        snapshot['items'][1:] = reversed(snapshot['items'][1:])
        self.assertTrue(module.queue_change_visible(snapshot, 'play_next', {'item_id': 'b'}))


class GuestBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, payload, guest_on=True, queue_items=None, buffered=None):
        calls = []
        queue_items = [dict(item) for item in (queue_items or [])]
        spotify = {'name': 'Premium', 'uri': 'spotify://track/1', 'media_type': 'track',
                   'provider': 'spotify', 'item_id': '1'}
        local = {'name': 'Local', 'uri': 'local://track/2', 'media_type': 'track',
                 'provider': 'local', 'item_id': '2'}
        class Context:
            def __init__(self, value): self.value = value
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            def raise_for_status(self): pass
            async def json(self): return self.value
        class HTTP(Context):
            def __init__(self, **kwargs): pass
            def post(self, *args, **kwargs): return Context({'access_token': 'test'})
            def get(self, url, **kwargs):
                if '_guest_mode' in url: return Context({'state': 'on' if guest_on else 'off'})
                return Context({'state': 'idle', 'attributes': {'active_queue': 'owner-speaker'}})
        class MA(Context):
            def __init__(self, *args, **kwargs):
                self.token = kwargs['token']
                self.index = 0 if queue_items else None
            async def send_command(self, name, **kwargs):
                calls.append((name, kwargs, self.token))
                if name == 'music/search': return {'tracks': [spotify, local]}
                if name == 'music/item_by_uri': return local if kwargs['uri'].startswith('local:') else spotify
                if name == 'player_queues/play_media': return None
                if name == 'player_queues/all': return [{'queue_id': 'guest-speaker', 'items': len(queue_items),
                                                       'current_index': self.index, 'state': 'idle',
                                                       'index_in_buffer': buffered}]
                if name == 'player_queues/items':
                    offset = kwargs.get('offset', 0)
                    return queue_items[offset:offset + kwargs.get('limit', 100)]
                if name in ('player_queues/delete_item', 'player_queues/move_item', 'player_queues/play_index'):
                    item_id = kwargs.get('queue_item_id') or kwargs.get('item_id_or_index') or kwargs.get('index')
                    position = next(i for i, item in enumerate(queue_items) if item['queue_item_id'] == item_id)
                    if name.endswith('delete_item'): queue_items.pop(position)
                    elif name.endswith('play_index'): self.index = position
                    else:
                        shift = kwargs['pos_shift']
                        target = position + shift if shift else (self.index or 0)
                        # Mirror the server's idle-state shortcut and committed boundary.
                        if buffered is not None and target <= buffered: return None
                        queue_items.insert(target, queue_items.pop(position))
                    return None
                raise AssertionError(name)
        def read(path):
            if str(path).endswith('/auth'):
                return json.dumps({'data': {'users': [{'id': 'owner', 'is_owner': True}],
                    'refresh_tokens': [{'user_id': 'owner', 'token_type': 'normal', 'token': 'test', 'client_id': 'test'}]}})
            if str(path).endswith('core.config_entries'):
                return json.dumps({'data': {'entries': [{'domain': 'music_assistant', 'data': {'url': 'test', 'token': 'admin'}}]}})
            if str(path).endswith('accounts.json'):
                return json.dumps({'echo_show_1': {'player_id': 'guest-speaker', 'token': 'guest', 'source_ids': ['local']}})
            raise AssertionError(path)
        package = str(Path(__file__).parents[1] / 'packages')
        with patch.dict(sys.modules, {'aiohttp': types.SimpleNamespace(ClientSession=HTTP, ClientTimeout=lambda **kw: None),
                'music_assistant_client': types.SimpleNamespace(MusicAssistantClient=MA)}), patch.object(Path, 'read_text', read):
            with patch.object(sys, 'path', [package] + sys.path), patch.object(Path, 'mkdir'), \
                    patch.object(Path, 'open', mock_open()), patch.object(module.fcntl, 'flock'):
                result = await module.run({'scope': 'echo_show_1'} | payload)
        return result, calls

    async def test_guest_search_filters_spotify_and_uses_guest_token(self):
        result, calls = await self.request({'action': 'search', 'query': 'music'})
        self.assertEqual([x['name'] for x in result['items']], ['Local'])
        self.assertTrue(all(token == 'guest' for _, _, token in calls))

    async def test_guest_queue_cannot_follow_an_owner_group(self):
        _, calls = await self.request({'action': 'queue'})
        self.assertEqual(calls[-1][1]['queue_id'], 'guest-speaker')

    async def test_guest_cannot_enqueue_spotify(self):
        with self.assertRaisesRegex(ValueError, 'Only local music'):
            await self.request({'action': 'enqueue', 'uri': 'spotify://track/1', 'option': 'add'})

    async def test_guest_mode_required(self):
        with self.assertRaisesRegex(ValueError, 'only available in guest mode'):
            await self.request({'action': 'queue'}, guest_on=False)

    async def test_guest_cannot_toggle_owner_autoplay(self):
        with self.assertRaisesRegex(ValueError, 'only available in owner mode'):
            await self.request({'action': 'autoplay'})

    async def test_queue_options_target_only_guest_speaker(self):
        for option in ('replace', 'next', 'add'):
            result, calls = await self.request({'action': 'enqueue', 'uri': 'local://track/2', 'option': option})
            self.assertTrue(result['ok'])
            name, args, token = calls[-1]
            self.assertEqual(name, 'player_queues/play_media')
            self.assertEqual(args['option'], option)
            self.assertEqual(args['queue_id'], 'guest-speaker')
            self.assertFalse(args['radio_mode'])
            self.assertEqual(token, 'guest')

    async def test_guest_can_remove_only_an_upcoming_item_from_own_queue(self):
        items = [{'queue_item_id': 'current'}, {'queue_item_id': 'future'}]
        result, calls = await self.request({'action': 'remove', 'item_id': 'future'}, queue_items=items)
        self.assertTrue(result['ok'])
        self.assertEqual(next(c for c in calls if c[0] == 'player_queues/delete_item'), ('player_queues/delete_item',
            {'queue_id': 'guest-speaker', 'item_id_or_index': 'future'}, 'guest'))

    async def test_current_or_stale_queue_items_cannot_be_removed(self):
        items = [{'queue_item_id': 'current'}, {'queue_item_id': 'future'}]
        for item_id in ('current', 'already-gone'):
            with self.assertRaises(ValueError):
                await self.request({'action': 'remove', 'item_id': item_id}, queue_items=items)

    async def test_stale_speaker_or_group_cannot_be_removed_from(self):
        for extra in ({'player': 'media_player.kitchen'}, {'queue': 'owner-speaker'}):
            with self.assertRaises(ValueError):
                await self.request({'action': 'remove', 'item_id': 'future'} | extra)

    async def test_guest_can_move_and_jump_only_in_own_queue(self):
        items = [{'queue_item_id': item} for item in ('current', 'first', 'second')]
        for direction, item, neighbour in ((-1, 'second', 'first'), (1, 'first', 'second')):
            result, calls = await self.request({'action':'move', 'item_id':item,
                'direction':direction, 'neighbour_id':neighbour}, queue_items=items)
            self.assertTrue(result['ok'])
            self.assertEqual(next(c for c in calls if c[0] == 'player_queues/move_item'), ('player_queues/move_item',
                {'queue_id':'guest-speaker', 'queue_item_id':item, 'pos_shift':direction}, 'guest'))
        _, calls = await self.request({'action':'play_item', 'item_id':'second'}, queue_items=items)
        self.assertEqual(next(c for c in calls if c[0] == 'player_queues/play_index'), ('player_queues/play_index',
            {'queue_id':'guest-speaker', 'index':'second'}, 'guest'))

    async def test_queue_moves_reject_stale_neighbours_boundaries_and_current_item(self):
        items = [{'queue_item_id': item} for item in ('current', 'first', 'second')]
        invalid = [
            {'item_id':'current', 'direction':1, 'neighbour_id':'first'},
            {'item_id':'first', 'direction':-1, 'neighbour_id':'current'},
            {'item_id':'second', 'direction':1},
            {'item_id':'second', 'direction':-1, 'neighbour_id':'stale'},
            {'item_id':'second', 'direction':True, 'neighbour_id':'first'},
            {'item_id':'gone', 'direction':-1, 'neighbour_id':'first'},
        ]
        for payload in invalid:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                await self.request({'action':'move'} | payload, queue_items=items)

    async def test_play_next_returns_updated_queue_and_artwork_without_skipping(self):
        items = [{'queue_item_id': item, 'image': 'https://example.com/cover.jpg'}
                 for item in ('current', 'first', 'second')]
        result, calls = await self.request({'action': 'play_next', 'item_id': 'second'}, queue_items=items)
        self.assertEqual([item['id'] for item in result['items']], ['current', 'second', 'first'])
        self.assertTrue(result['items'][0]['current'])
        self.assertEqual(result['items'][1]['image'], 'https://example.com/cover.jpg')
        self.assertIn(('player_queues/move_item', {'queue_id': 'guest-speaker',
                      'queue_item_id': 'second', 'pos_shift': -1}, 'guest'), calls)
        self.assertFalse(any(name == 'player_queues/play_index' for name, _, _ in calls))
        _, calls = await self.request({'action': 'play_next', 'item_id': 'first'}, queue_items=items)
        self.assertFalse(any(name == 'player_queues/move_item' for name, _, _ in calls))
        with self.assertRaises(ValueError):
            await self.request({'action': 'play_next', 'item_id': 'current'}, queue_items=items)
        result, _ = await self.request({'action': 'play_next', 'item_id': 'second'},
                                       queue_items=items, buffered=0)
        self.assertEqual([item['id'] for item in result['items']], ['current', 'second', 'first'])
        with self.assertRaisesRegex(ValueError, 'already buffered'):
            await self.request({'action': 'play_next', 'item_id': 'second'},
                               queue_items=items, buffered=1)

    async def test_jump_rejects_stale_item_and_does_not_restart_current_track(self):
        items = [{'queue_item_id': item} for item in ('current', 'future')]
        _, calls = await self.request({'action':'play_item', 'item_id':'current'}, queue_items=items)
        self.assertFalse(any(name=='player_queues/play_index' for name, _, _ in calls))
        with self.assertRaises(ValueError):
            await self.request({'action':'play_item', 'item_id':'gone'}, queue_items=items)
        for action in ('move', 'play_item'):
            with self.assertRaises(ValueError):
                await self.request({'action':action, 'item_id':'future', 'queue':'owner-speaker'}, queue_items=items)


if __name__ == '__main__':
    unittest.main()
