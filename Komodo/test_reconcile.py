import contextlib
import io
import json
import unittest
from unittest.mock import patch

import reconcile


class ReconcileTests(unittest.TestCase):
    def test_inventory_unique_and_complete(self):
        stacks = json.loads((reconcile.ROOT / 'inventory.json').read_text())['stacks']
        self.assertEqual(len(stacks), 18)
        self.assertEqual(len({s['name'] for s in stacks}), 18)
        self.assertEqual(len({(s['server'], s['project']) for s in stacks}), 18)
        self.assertEqual(sum(s['server'] == 'Local' for s in stacks), 11)
        for stack in stacks:
            self.assertNotIn('UbuntuDesktop', stack['directory'])
            self.assertFalse(reconcile.desired_config(stack)['auto_update'])

    def test_voice_secret_env_not_tracked_or_overwritten(self):
        stack = dict(name='voice', server='Local', project='voiceassistant',
                     directory='/example', files=['compose.yaml'], profiles=['recognition'])
        wanted = reconcile.desired_config(stack)
        self.assertNotEqual(wanted['env_file_path'], '.env')
        self.assertEqual(wanted['additional_env_files'], [{'path': '.env', 'track': False}])
        self.assertEqual(wanted['environment'], 'COMPOSE_PROFILES=recognition\n')

    def test_local_builds_and_guarded_stack(self):
        base = dict(server='ubuntu-nas', project='test', directory='/example', files=['compose.yaml'])
        config = reconcile.desired_config(dict(base, local_build=True, poll_for_updates=False))
        self.assertFalse(config['auto_pull'])
        self.assertFalse(config['poll_for_updates'])
        guarded = reconcile.desired_config(dict(base, monitor_only=True))
        self.assertFalse(guarded['auto_pull'])
        self.assertEqual(guarded['pre_deploy']['command'].strip(), '/bin/false')

    def test_resource_ids(self):
        self.assertEqual(reconcile.resource_id({'id': 'plain'}), 'plain')
        self.assertEqual(reconcile.resource_id({'_id': {'$oid': 'bson'}}), 'bson')

    def test_refuse_deletion_if_detach_readback_fails(self):
        def fake(category, kind, **params):
            if kind == 'GetStack':
                return {'config': {'server_id': 'still-attached', 'swarm_id': ''},
                        'info': {'deployed_contents': [{'path': 'UbuntuDesktop/old/compose.yaml'}]}}
            if kind == 'DeleteStack':
                self.fail('Must never delete an attached Stack')
        with patch.object(reconcile, 'snapshot'), patch.object(reconcile, 'api', side_effect=fake):
            with self.assertRaisesRegex(RuntimeError, 'Refusing to delete'):
                reconcile.reimport_migrated()

    def test_reimport_detaches_before_delete_and_preserves_config(self):
        attached = True
        deleted = False
        calls = []
        def fake(category, kind, **params):
            nonlocal attached, deleted
            calls.append(kind)
            if kind == 'GetStack':
                return {'config': {'server_id': 'original' if attached else '', 'swarm_id': ''},
                        'info': {'deployed_contents': [{'path': 'UbuntuDesktop/old/compose.yaml'}]}}
            if kind == 'UpdateStack':
                self.assertEqual(params['config'], {'server_id': '', 'swarm_id': ''})
                attached = False
            if kind == 'DeleteStack':
                self.assertFalse(attached)
                deleted = True
            if kind == 'CreateStack':
                self.assertTrue(deleted)
                self.assertEqual(params['config']['server_id'], 'original')
                attached, deleted = True, False
        with patch.object(reconcile, 'snapshot'), patch.object(reconcile, 'api', side_effect=fake):
            with contextlib.redirect_stdout(io.StringIO()):
                reconcile.reimport_migrated()
        self.assertEqual(calls.count('DeleteStack'), 5)
        self.assertNotIn('DeployStack', calls)


if __name__ == '__main__':
    unittest.main()
