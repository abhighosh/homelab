import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('boot', Path(__file__).with_name('pi-network-boot-recovery.py'))
boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)


def info(running=True, attached=True, health='healthy'):
    return {'state': {'Running': running, 'Health': {'Status': health}},
            'project': 'adguardhome', 'networks': {'proxy': {
                'IPAddress': '172.24.0.9', 'Gateway': '172.24.0.1',
                'EndpointID': 'endpoint'}} if attached else {}}


class BootRecoveryTests(unittest.TestCase):
    def test_healthy_not_restarted(self):
        with patch.object(boot, 'inspect', return_value=info()), patch.object(boot, 'run') as run:
            self.assertTrue(boot.recover_container(boot.TARGETS[0]))
            run.assert_not_called()

    def test_unhealthy_attached_not_restarted(self):
        with patch.object(boot, 'inspect', return_value=info(health='starting')), patch.object(boot, 'run') as run:
            self.assertFalse(boot.recover_container(boot.TARGETS[0]))
            run.assert_not_called()

    def test_stopped_started_only(self):
        with patch.object(boot, 'inspect', side_effect=[info(False), info()]), patch.object(boot, 'run') as run:
            self.assertTrue(boot.recover_container(boot.TARGETS[0]))
            self.assertEqual(run.call_args.args[0], ['/usr/bin/docker', 'start', 'adguard-home'])

    def test_missing_network_recreated_without_pull(self):
        with patch.object(boot, 'inspect', side_effect=[info(attached=False), info()]), patch.object(boot, 'run') as run:
            self.assertTrue(boot.recover_container(boot.TARGETS[0]))
            argv = run.call_args.args[0]
            self.assertIn('--force-recreate', argv)
            self.assertIn('--no-deps', argv)
            self.assertEqual(argv[argv.index('--pull') + 1], 'never')
            self.assertNotIn('--volumes', argv)

    def test_failed_bind_then_missing_network(self):
        with patch.object(boot, 'inspect', side_effect=[info(False, False), info(True, False), info()]), patch.object(boot, 'run') as run:
            self.assertTrue(boot.recover_container(boot.TARGETS[0]))
            self.assertEqual(run.call_count, 2)

    def test_wrong_owner_rejected(self):
        value = info();value['project'] = 'other'
        with patch.object(boot, 'inspect', return_value=value), patch.object(boot, 'run') as run:
            with self.assertRaises(RuntimeError):boot.recover_container(boot.TARGETS[0])
            run.assert_not_called()

    def test_restarting_not_interrupted(self):
        value = info();value['state']['Restarting'] = True
        with patch.object(boot, 'inspect', return_value=value), patch.object(boot, 'run') as run:
            self.assertFalse(boot.recover_container(boot.TARGETS[0]))
            run.assert_not_called()

    def test_missing_address_no_container_actions(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(boot, 'STATE', Path(tmp)/'state'), patch.object(boot, 'BACKUP_LOCK', Path(tmp)/'lock'), patch.object(boot, 'local_addresses', return_value={'192.168.0.220'}), patch.object(boot, 'recover_container') as recover:
            self.assertEqual(boot.main(True), 0)
            recover.assert_not_called()

    def test_complete_or_pause_prevents_actions(self):
        for marker in ('complete', 'paused'):
            with tempfile.TemporaryDirectory() as tmp, patch.object(boot, 'STATE', Path(tmp)), patch.object(boot, 'local_addresses') as addresses:
                (Path(tmp)/marker).touch()
                self.assertEqual(boot.main(True), 0)
                addresses.assert_not_called()

    def test_success_marks_boot_complete(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(boot, 'STATE', Path(tmp)/'state'), patch.object(boot, 'BACKUP_LOCK', Path(tmp)/'lock'), patch.object(boot, 'local_addresses', return_value={'192.168.0.220','100.99.54.40'}), patch.object(boot, 'recover_container', return_value=True), patch.object(boot, 'dns_ready', return_value=True), patch.object(boot, 'proxy_ready', return_value=True), patch.object(boot, 'consumer_dns_ready', return_value=True), patch.object(boot, 'retry_hive_if_startup_timeout'):
            self.assertEqual(boot.main(True), 0)
            self.assertTrue((Path(tmp)/'state'/'complete').exists())

    def test_consumer_dns_failure_does_not_mark_complete(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(boot, 'STATE', Path(tmp)/'state'), patch.object(boot, 'BACKUP_LOCK', Path(tmp)/'lock'), patch.object(boot, 'local_addresses', return_value={'192.168.0.220','100.99.54.40'}), patch.object(boot, 'recover_container', return_value=True), patch.object(boot, 'dns_ready', return_value=True), patch.object(boot, 'proxy_ready', return_value=True), patch.object(boot, 'consumer_dns_ready', return_value=False), patch.object(boot, 'retry_hive_if_startup_timeout') as hive:
            self.assertEqual(boot.main(True), 0)
            self.assertFalse((Path(tmp)/'state'/'complete').exists())
            hive.assert_not_called()

    def test_consumer_probes_are_read_only(self):
        with patch.object(boot, 'run', return_value='') as run:
            self.assertTrue(boot.consumer_dns_ready())
            self.assertEqual(run.call_count, 2)
            for call in run.call_args_list:
                self.assertEqual(call.args[0][:2], ['/usr/bin/docker', 'exec'])

    def test_consumer_timeout_still_checks_other_consumer(self):
        with patch.object(boot, 'run', side_effect=[boot.subprocess.TimeoutExpired('probe',10), '']) as run:
            self.assertFalse(boot.consumer_dns_ready())
            self.assertEqual(run.call_count, 2)

    def test_backup_pause_defers_recovery(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(boot, 'STATE', Path(tmp)/'state'), patch.object(boot, 'BACKUP_LOCK', Path(tmp)/'lock'), patch.object(boot.fcntl, 'flock', side_effect=BlockingIOError), patch.object(boot, 'local_addresses') as addresses:
            self.assertEqual(boot.main(True), 0)
            addresses.assert_not_called()

    def test_dns_failure_does_not_mark_complete(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(boot, 'STATE', Path(tmp)/'state'), patch.object(boot, 'BACKUP_LOCK', Path(tmp)/'lock'), patch.object(boot, 'local_addresses', return_value={'192.168.0.220','100.99.54.40'}), patch.object(boot, 'recover_container', return_value=True), patch.object(boot, 'dns_ready', return_value=False), patch.object(boot, 'retry_hive_if_startup_timeout') as hive:
            self.assertEqual(boot.main(True), 0)
            self.assertFalse((Path(tmp)/'state'/'complete').exists())
            hive.assert_not_called()


if __name__ == '__main__':
    unittest.main()
