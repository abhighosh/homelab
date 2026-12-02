import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parents[1] / 'packages'))
from echo_camera_auth_repair import missing_credentials, repair_device
from echo_camera_snapshot_setup import camera_template, local_template


def fixture(password=None):
    server = {'id':'nas','name':'Go2RTC','baseUrl':'http://nas:1984','username':'viewer'}
    if password is not None:
        server['password'] = password
    return {'servers':[server], 'cameras':[{'id':'live'},{'id':'still','entityId':'camera.local'}],
            'views':[{'id':'manual','cameraIds':['live']},{'id':'dual','cameraIds':['live','still']}]}


class CredentialTemplateTests(unittest.TestCase):
    def test_full_export_keeps_secrets_when_localising(self):
        import json
        original = fixture('test-secret')
        config = camera_template({'settings':{'camera.config':json.dumps(original)}})
        local = local_template(config, 'camera.echo_automatic_snapshot_echo_show_3')
        self.assertEqual(local['servers'], original['servers'])

    def test_redacted_template_rejected(self):
        value = fixture()
        value['servers'][0]['passwordSet'] = True
        with self.assertRaises(ValueError):
            camera_template({'settings':{'camera.config':value}})

    def test_existing_password_not_overwritten(self):
        self.assertEqual(missing_credentials(fixture('owner-choice'),fixture('test-secret')),[])

    def test_wrong_server_address_or_user_rejected(self):
        for field in ('id','baseUrl','username'):
            value=fixture()
            value['servers'][0][field]='different'
            with self.assertRaises(ValueError):
                missing_credentials(value,fixture('test-secret'))


class OnlineRepairTests(unittest.IsolatedAsyncioTestCase):
    async def run_repair(self, identity='expected', probe_ok=True):
        config=fixture()
        # The broken enrollment retained this UI-only marker, not the secret.
        config['servers'][0]['passwordSet']=True
        calls=[]
        async def api(path, data=None):
            calls.append(path)
            if path=='fleet/identity':return {'id':identity}
            if path=='config/export':return {'settings':{'camera.config':copy.deepcopy(config)}}
            if path=='commands/cameraPutServer':
                config['servers'][0].update(data)
                config['servers'][0].pop('passwordSet',None)
                return {}
            raise AssertionError(path)
        async def probe(server):
            calls.append('probe')
            if not probe_ok:raise RuntimeError('authentication failed')
        count=await repair_device({'kiosk_id':'expected'},api,fixture('test-secret'),probe)
        return count,config,calls

    async def test_only_password_changes_and_probe_precedes_write(self):
        count,actual,calls=await self.run_repair()
        self.assertEqual(count,1)
        self.assertEqual(actual,fixture('test-secret'))
        self.assertLess(calls.index('probe'),calls.index('commands/cameraPutServer'))

    async def test_wrong_device_cannot_be_modified(self):
        with self.assertRaises(ValueError):await self.run_repair(identity='wrong')

    async def test_bad_upstream_credential_stops_repair(self):
        with self.assertRaises(RuntimeError):await self.run_repair(probe_ok=False)


if __name__=='__main__':unittest.main()
