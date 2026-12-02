"""No network or device writes: fleet localisation and guest privacy tests."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).parents[1] / 'packages'))
from echo_camera_auto_view import enrolled_devices, owner_mode
from echo_camera_snapshot_setup import local_template, local_camera_profiles
from echo_camera_notify import notify_device
from echo_camera_snapshots import snapshot_view_matches


class FleetTests(unittest.TestCase):
    def test_another_shows_snapshot_is_rejected_even_when_view_ids_match(self):
        config={'views':[{'id':'dual','grid':2,'cameraIds':['live','still']}],
                'cameras':[{'id':'still','entityId':'camera.bedroom'}]}
        self.assertTrue(snapshot_view_matches(config,'dual','camera.bedroom'))
        self.assertFalse(snapshot_view_matches(config,'dual','camera.study'))
        self.assertFalse(snapshot_view_matches(config,'missing','camera.study'))

    def test_new_enrolled_shows_are_discovered_without_code_changes(self):
        self.assertEqual(enrolled_devices({'echo_show_3':{},'echo_show_1':{},'untrusted':{},'echo_show_0':{}}),
                         ('echo_show_1','echo_show_3'))

    def test_only_explicit_owner_mode_can_receive_camera_events(self):
        for state in ('on','unknown','unavailable',None,''):
            self.assertFalse(owner_mode(state))
        self.assertTrue(owner_mode('off'))

    def test_template_rebinds_only_automatic_snapshots_and_keeps_ids(self):
        original={'cameras':[{'id':'snapshot','entityId':'camera.echo_automatic_snapshot_echo_show_1'},
                             {'id':'live','streamName':'echo_snug.mp4'}],
                  'views':[{'id':'dual','cameraIds':['live','snapshot']}]}
        copied=local_template(original,'camera.echo_automatic_snapshot_echo_show_3')
        self.assertEqual(copied['cameras'][0]['entityId'],'camera.echo_automatic_snapshot_echo_show_3')
        self.assertEqual(copied['views'],original['views'])
        self.assertEqual(copied['cameras'][1],original['cameras'][1])
        self.assertEqual(original['cameras'][0]['entityId'],'camera.echo_automatic_snapshot_echo_show_1')

    def test_fleet_excludes_camera_config_without_unsharing_other_settings(self):
        original=[{'name':'Echo Shows','excluded':['screensaver.enabled'],'categories':['Screensaver','Cameras']},
                  {'name':'Other','excluded':[]}]
        updated=local_camera_profiles(original)
        self.assertEqual(set(updated[0]['excluded']),{'screensaver.enabled','camera.config'})
        self.assertEqual(updated[0]['categories'],original[0]['categories'])
        self.assertEqual(updated[1],original[1])
        self.assertEqual(local_camera_profiles(updated),updated)


class NotificationPrivacyTests(unittest.IsolatedAsyncioTestCase):
    async def run_case(self, states, identity='expected'):
        calls=[]
        async def ha(entity): return states.pop(0)
        async def kiosk(path, payload=None):
            calls.append(path)
            return {'id':identity}
        result=await notify_device('echo_show_3',{'kiosk_id':'expected'},ha,kiosk,{'duration':3})
        return result,calls

    async def test_guest_and_unknown_never_contact_device(self):
        for state in ('on','unknown','unavailable'):
            result,calls=await self.run_case([state])
            self.assertEqual(calls,[])

    async def test_switching_to_guest_during_discovery_suppresses_notification(self):
        result,calls=await self.run_case(['off','on','on'])
        self.assertEqual(calls,['fleet/identity'])

    async def test_owner_uses_native_notification(self):
        result,calls=await self.run_case(['off','on','off','on'])
        self.assertEqual(calls,['fleet/identity','commands/showNotification'])
        self.assertEqual(result,'notified')

    async def test_wrong_device_identity_is_rejected(self):
        with self.assertRaises(RuntimeError):
            await self.run_case(['off','on'],identity='wrong')

    async def test_sleep_and_unavailable_screen_never_contact_device(self):
        for screen in ('off','unknown','unavailable',None):
            result,calls=await self.run_case(['off',screen])
            self.assertEqual(calls,[])
            self.assertEqual(result,'screen asleep or unavailable')

    async def test_sleep_during_discovery_suppresses_notification(self):
        result,calls=await self.run_case(['off','on','off','off'])
        self.assertEqual(calls,['fleet/identity'])
        self.assertEqual(result,'screen put to sleep during discovery')


if __name__=='__main__':unittest.main()
