from pathlib import Path
import sys
import unittest
import types
import json
from unittest.mock import AsyncMock, patch
import yaml
from jinja2 import Environment, StrictUndefined

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'packages'))
with patch.dict(sys.modules, {'music_assistant_client': types.SimpleNamespace(MusicAssistantClient=object)}):
    from echo_guest_music import approved_item, device_key


class GuestMusicTests(unittest.TestCase):
    def test_volume_step_commands_for_all_guest_players(self):
        root = Path(__file__).parents[1] / 'packages'
        for number in range(1, 7):
            suffix = '' if number == 1 else '_' + str(number)
            config = yaml.safe_load((root / f'echo_guest_music{suffix}.yaml').read_text())
            player = config['media_player'][0]
            for action, operation in (('volume_up', 'up'), ('volume_down', 'down'), ('volume_set', 'set')):
                command = player['commands'][action]
                self.assertEqual(command['action'], f'script.echo_show_{number}_guest_volume')
                self.assertEqual(command['data']['operation'], operation)
            sequence = config['script'][f'echo_show_{number}_guest_volume']['sequence']
            self.assertEqual(sequence[0]['entity_id'], f'input_boolean.echo_show_{number}_guest_mode')
            self.assertEqual(sequence[0]['state'], 'on')
            self.assertEqual(sequence[-1]['action'], 'number.set_value')
            native = sequence[-1]['target']['entity_id']
            self.assertTrue(native.endswith('_media_volume'))
            feedback = config['template'][0]['sensor'][0]['attributes']['volume_level']
            self.assertIn(native, feedback)
            self.assertNotIn('shell_command', str(sequence))

    def test_direct_volume_bounds_and_validation(self):
        config = yaml.safe_load((Path(__file__).parents[1] / 'packages/echo_guest_music_3.yaml').read_text())
        sequence = config['script']['echo_show_3_guest_volume']['sequence']
        env = Environment(undefined=StrictUndefined)
        env.globals['is_number'] = lambda value: str(value).replace('.', '', 1).isdigit()
        condition = env.from_string(sequence[1]['value_template'])
        value = env.from_string(sequence[-1]['data']['value'])
        for operation, current, level, expected in [('up', 98, None, 100), ('down', 2, None, 0), ('up', 40, None, 45), ('set', 40, 0.42, 42)]:
            args = {'operation': operation, 'states': lambda e, c=current: str(c)}
            if level is not None: args['level'] = level
            self.assertEqual(condition.render(**args).strip(), 'True')
            self.assertEqual(float(value.render(**args)), expected)
        for operation, current, level in [('set', 40, 2), ('set', 40, 'bad'), ('up', 'unavailable', None), ('bad', 40, None)]:
            self.assertEqual(condition.render(operation=operation, level=level, states=lambda e,c=current:str(c)).strip(), 'False')

    def test_additional_device_keys(self):
        for number in (1, 2, 3, 4, 5, 6, 10):
            value = f'echo_show_{number}'
            self.assertEqual(device_key(value), value)

    def test_device_keys_cannot_escape_private_store(self):
        for value in ('../echo_show_3', 'echo_show_0', 'echo_show_03', 'owner', 'echo_show_3/keys'):
            with self.assertRaises(ValueError):
                device_key(value)

    def test_spotify_is_not_approved(self):
        item = dict(name='Album', media_type='album', provider='spotify', item_id='123')
        self.assertIsNone(approved_item(item, {'filesystem_local'}))

    def test_merged_item_uses_local_mapping(self):
        item = dict(name='Album', media_type='album', provider='library', item_id='12',
                    provider_mappings=[dict(provider_instance='spotify', item_id='s'),
                                       dict(provider_instance='filesystem_local', item_id='a')])
        self.assertEqual(approved_item(item, {'filesystem_local'})['uri'],
                         'filesystem_local://album/a')

    def test_unavailable_mapping_is_not_approved(self):
        item = dict(name='Station', media_type='radio', provider='library', item_id='1',
                    provider_mappings=[dict(provider_instance='radiobrowser', item_id='a', available=False)])
        self.assertIsNone(approved_item(item, {'radiobrowser'}))

class GuestVolumeStepTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_steps_use_enrolled_output_not_callers_output(self):
        with patch.dict(sys.modules, {'music_assistant_client': types.SimpleNamespace(MusicAssistantClient=object)}):
            import echo_guest_music as music
        for action in ('volume_up', 'volume_down'):
            client = types.SimpleNamespace(send_command=AsyncMock())
            class ClientContext:
                async def __aenter__(self): return client
                async def __aexit__(self, *args): pass
            entries = {'data': {'entries': [{'domain': 'music_assistant', 'data': {'url': 'http://test'}}]}}
            accounts = {'echo_show_3': {'token': 'test-token', 'player_id': 'enrolled-kitchen-echo'}}
            def read(path, *args, **kwargs):
                return json.dumps(entries if str(path).endswith('core.config_entries') else accounts)
            with self.subTest(action=action), patch.dict(sys.modules, {
                'music_assistant_client': types.SimpleNamespace(MusicAssistantClient=lambda *a, **kw: ClientContext())
            }), patch.object(Path, 'read_text', read), patch.object(music, 'require_guest', new_callable=AsyncMock) as guard:
                result = await music.run({'action': action, 'player_id': 'other-speaker'}, 'echo_show_3')
                self.assertTrue(result['ok'])
                guard.assert_awaited_once_with('echo_show_3')
                client.send_command.assert_awaited_once_with('players/cmd/' + action, player_id='enrolled-kitchen-echo')


if __name__ == '__main__':
    unittest.main()
