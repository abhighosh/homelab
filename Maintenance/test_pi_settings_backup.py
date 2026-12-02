"""Offline tests: temporary directories only; no real Docker or backup mount."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('pi_backup', Path(__file__).with_name('pi-settings-backup.py'))
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.mount = Path(self.tmp.name)
        self.snapshots = self.mount / 'snapshots'
        self.snapshots.mkdir()
        for name, value in [('MOUNT', self.mount), ('SNAPSHOTS', self.snapshots),
                            ('RECOVERY', self.mount / 'private/recovery.json')]:
            p = patch.object(backup, name, value)
            p.start(); self.addCleanup(p.stop)

    def directory(self, name):
        p = self.snapshots / name
        p.mkdir()
        return p

    def test_partial_cleanup_does_not_select_completed_or_unknown(self):
        old = self.directory('2026-11-01T030000Z')
        partial = self.directory('.2026-11-08T030000Z.incomplete')
        self.directory('unrelated')
        with patch.object(backup, 'remove_snapshot') as remove:
            backup.cleanup_partials()
        remove.assert_called_once_with(partial)
        self.assertTrue(old.exists())

    def test_retention_preserves_newest_two(self):
        paths = [self.directory(f'2026-11-0{i}T030000Z') for i in [1, 2, 3]]
        with patch.object(backup, 'remove_snapshot') as remove:
            backup.prune_count(2)
        remove.assert_called_once_with(paths[0], protect=paths[2])

    def test_capacity_never_removes_only_complete_backup(self):
        self.directory('2026-11-01T030000Z')
        with patch.object(backup.shutil, 'disk_usage', return_value=SimpleNamespace(free=0)), \
                patch.object(backup, 'remove_snapshot') as remove:
            with self.assertRaises(RuntimeError):
                backup.make_space(100)
        remove.assert_not_called()

    def test_capacity_prunes_oldest_before_using_newest(self):
        old = self.directory('2026-11-01T030000Z')
        newest = self.directory('2026-11-02T030000Z')
        with patch.object(backup.shutil, 'disk_usage', side_effect=[SimpleNamespace(free=0), SimpleNamespace(free=200)]), \
                patch.object(backup, 'remove_snapshot') as remove:
            backup.make_space(100)
        remove.assert_called_once_with(old, protect=newest)

    def test_remove_refuses_protected_symlink_and_broad_paths(self):
        newest = self.directory('2026-11-01T030000Z')
        link = self.snapshots / '2026-11-02T030000Z'
        link.symlink_to(newest, target_is_directory=True)
        for path, protect in [(newest, newest), (link, None), (self.snapshots, None), (Path('/'), None)]:
            with self.subTest(path=path), self.assertRaises(RuntimeError):
                backup.remove_snapshot(path, protect)

    def test_rsync_swap_exclusion_and_incremental_estimate(self):
        with patch.object(backup, 'swap_excludes', return_value=['/custom-swap']):
            args = backup.rsync_command('/', self.mount/'new', self.mount/'old', dry=True)
        self.assertIn('--exclude=/var/swap', args)
        self.assertIn('--exclude=/custom-swap', args)
        self.assertIn('--dry-run', args)
        self.assertIn('-aH',args)
        self.assertNotIn('-aAXH',args)
        self.assertIn('--link-dest='+str(self.mount/'old'), args)
        self.assertEqual(backup.transferred_size('Total transferred file size: 1,234 bytes\n'), 1234)
        with patch.object(backup,'swap_excludes',return_value=[]):
            self.assertIn('-aAXH',backup.rsync_command('/',self.mount/'real'))

    def test_recovery_explicitly_restarts_stopped_containers(self):
        container = 'a' * 64
        backup.save_recovery({'docker_was_active': True, 'running_containers': [container]})
        with patch.object(backup, 'run', return_value='{"Running":false,"Restarting":false}'), \
                patch.object(backup.subprocess, 'run') as run:
            backup.recover_services()
        self.assertIn(unittest.mock.call(['docker','start',container], check=True), run.call_args_list)
        self.assertFalse(backup.RECOVERY.exists())

    def test_failed_recovery_preserves_manifest(self):
        backup.save_recovery({'docker_was_active': True, 'running_containers': ['a'*64]})
        def command(args, **kwargs):
            if args[:2] == ['docker','start']:
                raise subprocess.CalledProcessError(1,args)
        with patch.object(backup, 'run', return_value='{"Running":false}'), \
                patch.object(backup.subprocess, 'run', side_effect=command):
            with self.assertRaises(RuntimeError):
                backup.recover_services()
        self.assertTrue(backup.RECOVERY.exists())

    def test_full_disk_before_backup_never_stops_docker(self):
        with patch.object(backup,'validate_mount'), patch.object(backup,'recover_services'), \
                patch.object(backup,'docker_inventory'), patch.object(backup,'plan_groups'), \
                patch.object(backup,'stage_backup'), patch.object(backup,'PLAN',self.mount/'plan.json'), \
                patch.object(backup,'estimate',return_value=500), \
                patch.object(backup,'make_space',side_effect=RuntimeError('full')), \
                patch.object(backup,'remove_snapshot'), patch.object(backup.subprocess,'run') as run:
            backup.PLAN.write_text('{}')
            with self.assertRaises(RuntimeError):
                backup.backup()
        run.assert_not_called()

    def test_sd_rsync_failure_cleans_partial_without_stopping_services(self):
        def command(args, **kwargs):
            if args[0]=='rsync':
                raise subprocess.CalledProcessError(11,args)
            return SimpleNamespace(returncode=0)
        with patch.object(backup,'validate_mount'), patch.object(backup,'recover_services') as recover, \
                patch.object(backup,'docker_inventory'), patch.object(backup,'plan_groups'), \
                patch.object(backup,'stage_backup'), patch.object(backup,'PLAN',self.mount/'plan.json'), \
                patch.object(backup,'estimate',return_value=500), patch.object(backup,'make_space'), \
                patch.object(backup,'save_recovery') as save, patch.object(backup,'run',return_value='a'*64), \
                patch.object(backup,'remove_snapshot') as remove, \
                patch.object(backup.subprocess,'run',side_effect=command):
            backup.PLAN.write_text('{}')
            with self.assertRaises(subprocess.CalledProcessError):
                backup.backup()
        self.assertEqual(recover.call_count,1)
        save.assert_not_called()
        self.assertEqual(remove.call_count,1)
        self.assertRegex(remove.call_args.args[0].name,backup.PARTIAL_RE)

    def inventory(self, name, source, destination='/data', running=True):
        return {'Name':'/'+name,'Id':name[0]*64,'State':{'Running':running},
                'Mounts':[{'Source':str(source),'Destination':destination,'RW':True}]}

    def test_unknown_writable_mount_is_rejected(self):
        a=self.inventory('app','/srv/app');b=self.inventory('new','/srv/new')
        config={'schema_version':1,'groups':[{'name':'app','containers':['app'],
                'mounts':[['app','/data']]}]}
        with self.assertRaisesRegex(RuntimeError,'Unclassified'):
            backup.plan_groups(config,{'app':a,'new':b})

    def test_shared_data_requires_same_consistency_group(self):
        a=self.inventory('app','/srv/shared');b=self.inventory('backend','/srv/shared')
        config={'schema_version':1,'groups':[
            {'name':name,'containers':[name],'mounts':[[name,'/data']]}
            for name in ['app','backend']]}
        with self.assertRaisesRegex(RuntimeError,'Overlapping'):
            backup.plan_groups(config,{'app':a,'backend':b})
        config['groups']=[{'name':'together','containers':['app','backend'],
                          'mounts':[['app','/data']]}]
        self.assertEqual(len(backup.plan_groups(config,{'app':a,'backend':b})),1)

    def test_staging_and_engine_excluded_from_online_root_copy(self):
        with patch.object(backup,'swap_excludes',return_value=[]):
            args=backup.rsync_command('/',self.mount/'seed')
        self.assertIn('--exclude=/var/lib/pi-settings-backup/***',args)
        self.assertIn('--exclude=/var/lib/docker/***',args)
        self.assertIn('--exclude=/home/abhi/.cache/***',args)

    def test_sd_copy_keeps_explicitly_staged_volume_data(self):
        with patch.object(backup,'swap_excludes',return_value=[]):
            args=backup.rsync_command('/stage/root/',self.mount/'sd',root_excludes=False)
        self.assertNotIn('--exclude=/var/lib/docker/***',args)
        self.assertNotIn('--exclude=/var/lib/pi-settings-backup/***',args)

    def test_group_failure_restarts_only_originally_running_containers(self):
        a=self.inventory('app',self.mount/'data');b=self.inventory('backend',self.mount/'data2',running=False)
        group={'name':'app','containers':['app','backend'],'paths':[self.mount/'data']}
        commands=[]
        def command(args,**kwargs):
            commands.append(args);return SimpleNamespace(returncode=0)
        with patch.object(backup,'copy_tree',side_effect=[None,RuntimeError('copy failed')]), \
                patch.object(backup,'save_recovery') as save, patch.object(backup,'recover_services') as recover, \
                patch.object(backup,'run',return_value='{"Running":false,"ExitCode":0}'), \
                patch.object(backup.subprocess,'run',side_effect=command):
            with self.assertRaisesRegex(RuntimeError,'copy failed'):
                backup.stage_group(group,{'app':a,'backend':b})
        self.assertEqual(save.call_args.args[0]['running_containers'],['a'*64])
        recover.assert_called_once()
        self.assertEqual(commands,[['docker','stop','--time','90','a'*64]])

    def test_group_preseed_is_online_final_copy_checksummed_then_recovery(self):
        events=[];device=self.inventory('app',self.mount/'data')
        group={'name':'app','containers':['app'],'paths':[self.mount/'data']}
        def copy(*args,**kwargs):events.append('final' if kwargs.get('checksum') else 'online')
        def command(args,**kwargs):events.append('stop');return SimpleNamespace(returncode=0)
        with patch.object(backup,'copy_tree',side_effect=copy),patch.object(backup,'save_recovery'), \
                patch.object(backup,'recover_services',side_effect=lambda:events.append('restart')), \
                patch.object(backup,'run',return_value='{"Running":false,"ExitCode":0}'), \
                patch.object(backup,'wait_ready'),patch.object(backup.subprocess,'run',side_effect=command):
            backup.stage_group(group,{'app':device})
        self.assertEqual(events,['online','stop','final','restart'])

    def test_killed_container_rejects_consistency_copy_but_recovers(self):
        group={'name':'app','containers':['app'],'paths':[self.mount/'data']}
        with patch.object(backup,'copy_tree') as copy,patch.object(backup,'save_recovery'), \
                patch.object(backup,'recover_services') as recover, \
                patch.object(backup,'run',return_value='{"Running":false,"ExitCode":137}'), \
                patch.object(backup.subprocess,'run'):
            with self.assertRaisesRegex(RuntimeError,'stop cleanly'):
                backup.stage_group(group,{'app':self.inventory('app',self.mount/'data')})
        self.assertEqual(copy.call_count,1)
        recover.assert_called_once()

    def test_new_recovery_manifest_does_not_require_docker_daemon_shutdown(self):
        backup.save_recovery({'schema_version':2,'running_containers':['a'*64]})
        with patch.object(backup,'run',return_value='{"Running":false}'), \
                patch.object(backup.subprocess,'run') as run:
            backup.recover_services()
        self.assertNotIn(unittest.mock.call(['systemctl','stop','docker.service','docker.socket'],check=True),run.call_args_list)
        self.assertFalse(backup.RECOVERY.exists())

    def test_checksummed_final_copy_repairs_same_size_same_mtime_seed(self):
        source=self.mount/'source';source.mkdir()
        target=self.mount/'target';target.mkdir()
        (source/'database').write_bytes(b'GOOD')
        (target/'database').write_bytes(b'BAD!')
        import os
        stamp=1700000000
        os.utime(source/'database',(stamp,stamp))
        os.utime(target/'database',(stamp,stamp))
        backup.copy_tree(source,target,checksum=True)
        self.assertEqual((target/'database').read_bytes(),b'GOOD')
        (source/'database').write_bytes(b'LIVE')
        self.assertEqual((target/'database').read_bytes(),b'GOOD')

    def test_publish_happens_after_staging_with_no_daemon_stop(self):
        events=[]
        def command(args,**kwargs):
            events.append(args)
            return SimpleNamespace(returncode=0)
        plan=self.mount/'plan.json';plan.write_text('{}')
        with patch.object(backup,'validate_mount'),patch.object(backup,'recover_services'), \
                patch.object(backup,'docker_inventory'),patch.object(backup,'plan_groups'), \
                patch.object(backup,'stage_backup',return_value=[]) as stage, \
                patch.object(backup,'PLAN',plan),patch.object(backup,'estimate',return_value=1), \
                patch.object(backup,'make_space'),patch.object(backup,'run',return_value='test'), \
                patch.object(backup.subprocess,'run',side_effect=command):
            backup.backup()
        stage.assert_called_once()
        self.assertEqual(len(backup.snapshots()),1)
        self.assertEqual(backup.snapshots(partial=True),[])
        self.assertTrue((backup.snapshots()[0]/'application-consistency.json').exists())
        self.assertTrue(all('stop' not in c for c in events))
        copies=[c for c in events if c[0]=='rsync']
        self.assertEqual(len(copies),2)
        self.assertEqual(copies[0][-2],str(backup.STAGING/'root')+'/')

    def test_shipped_plan_leaves_regenerable_voice_assets_online(self):
        config=json.loads(Path(__file__).with_name('pi-settings-backup-plan.json').read_text())
        stopped={n for g in config['groups'] for n in g['containers']}
        self.assertNotIn('voice-speech-to-phrase',stopped)
        self.assertNotIn('voice-piper',stopped)
        self.assertIn(['voice-speech-to-phrase','/train'],config['online_mounts'])
        self.assertIn(['voice-piper','/data'],config['online_mounts'])


if __name__ == '__main__':
    unittest.main()
