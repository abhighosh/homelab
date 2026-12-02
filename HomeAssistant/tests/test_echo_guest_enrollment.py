import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

dependency = types.ModuleType('music_assistant_client')
dependency.MusicAssistantClient = object
spec = importlib.util.spec_from_file_location('echo_guest_enrollment', Path(__file__).parents[1] / 'packages/echo_guest_enrollment.py')
enrollment = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'music_assistant_client': dependency}): spec.loader.exec_module(enrollment)


class EnrollmentTests(unittest.IsolatedAsyncioTestCase):
    async def test_combined_player_requires_single_canonical_sendspin_receiver(self):
        class Client:
            linked = ['receiver']
            provider = 'sendspin'
            parent = 'echo'
            async def send_command(self, command, **kwargs):
                if command == 'config/players/get': return {'provider': self.provider}
                return self.linked if kwargs['key'] == 'linked_protocol_ids' else self.parent
        client = Client()
        player = {'player_id': 'echo', 'provider': 'universal_player'}
        self.assertEqual(await enrollment.validate_receiver(client, player, 'receiver'), 'receiver')
        with self.assertRaises(ValueError): await enrollment.validate_receiver(client, player, None)
        client.linked = ['receiver', 'tv']
        with self.assertRaises(ValueError): await enrollment.validate_receiver(client, player, 'receiver')
        client.linked = ['receiver']; client.provider = 'airplay'
        with self.assertRaises(ValueError): await enrollment.validate_receiver(client, player, 'receiver')
        client.provider = 'sendspin'; client.parent = 'other-echo'
        with self.assertRaises(ValueError): await enrollment.validate_receiver(client, player, 'receiver')

    def test_sources_fail_closed(self):
        providers = [{'instance_id':'local','domain':'filesystem_local','available':True},
                     {'instance_id':'spotify','domain':'spotify','available':True}]
        self.assertEqual(enrollment.validate_sources(providers,['local','local']), ['local'])
        for sources in ([], ['spotify'], ['missing']):
            with self.assertRaises(ValueError): enrollment.validate_sources(providers,sources)
        providers[0]['available'] = False
        with self.assertRaises(ValueError): enrollment.validate_sources(providers,['local'])

    async def test_rerun_reuses_account_and_token_without_printing_credentials(self):
        calls=[]
        class Client:
            async def send_command(self, command, **kwargs):
                calls.append((command,kwargs))
                return {'providers':[{'instance_id':'local','domain':'filesystem_local','available':True}],
                        'players/all':[{'player_id':'echo-id','provider':'sendspin'}],
                        'auth/users':[{'user_id':'guest-id','username':'guest-echo-show-1'}],
                        'auth/user/update':{}}[command]
        stored={'echo_show_1':{'user_id':'guest-id','token':'private-token'}}
        with patch.object(enrollment,'save_store'):
            result=await enrollment.enroll(Client(),'echo_show_1','echo-id',['local'],stored)
        self.assertFalse(result['guest_mode_enabled'])
        self.assertNotIn('private-token',str(result))
        update=next(kwargs for command,kwargs in calls if command=='auth/user/update')
        self.assertEqual(update['player_filter'],['echo-id'])
        self.assertEqual(update['provider_filter'],['local'])
        self.assertFalse(any(command in ('auth/user/create','auth/token/create') for command,_ in calls))


if __name__ == '__main__': unittest.main()
