#!/usr/bin/env python3
"""SSD-staged Pi snapshots with per-application consistency and SD retention."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

MOUNT = Path('/mnt/pi-backup')
UUID = '68fe2eaa-ebd0-45c4-a810-b9051f8ad562'
SNAPSHOTS = MOUNT / 'snapshots'
RECOVERY = Path('/var/lib/pi-settings-backup/recovery.json')
STAGING = Path('/var/lib/pi-settings-backup/staging')
PLAN = Path('/etc/pi-settings-backup-plan.json')
COMPLETE_RE = re.compile(r'20\d\d-\d\d-\d\dT\d{6}Z')
PARTIAL_RE = re.compile(r'\.20\d\d-\d\d-\d\dT\d{6}Z\.incomplete')
MARGIN = 2 * 1024**3
EXCLUDES = [
    '/dev/***', '/proc/***', '/sys/***', '/run/***', '/tmp/***',
    '/mnt/***', '/media/***', '/var/cache/apt/archives/***',
    '/var/cache/man/***', '/var/lib/containerd/***',
    '/var/lib/docker/rootfs/***', '/var/lib/docker/tmp/***',
    '/var/log/journal/***', '/var/swap', '/swapfile', '/swap.img',
    '/var/lib/pi-settings-backup/***',
    # Docker is reconstructed from Compose; named-volume data is copied
    # explicitly from the reviewed plan, not by copying a live Docker engine.
    '/var/lib/docker/***',
    '/home/abhi/.cache/***',
    '/home/abhi/Docker/ESPresense/display/config/.esphome/***',
    '/home/abhi/Docker/HomeAssistant/config/.cache/***',
]


def log(message):
    print(message, flush=True)


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def validate_mount():
    # Verify the mount itself, not just a path residing on some filesystem.
    data = json.loads(run('findmnt', '--json', '--mountpoint', str(MOUNT),
                          '--output', 'TARGET,UUID,FSTYPE'))['filesystems']
    if len(data) != 1 or data[0]['uuid'] != UUID or data[0]['fstype'] != 'ext4':
        raise RuntimeError('Expected backup ext4 filesystem is not mounted')
    if MOUNT.is_symlink() or SNAPSHOTS.is_symlink():
        raise RuntimeError('Backup paths must not be symbolic links')
    SNAPSHOTS.mkdir(mode=0o700, exist_ok=True)


def snapshots(partial=False):
    pattern = PARTIAL_RE if partial else COMPLETE_RE
    return sorted(p for p in SNAPSHOTS.iterdir()
                  if pattern.fullmatch(p.name) and p.is_dir() and not p.is_symlink())


def remove_snapshot(path, protect=None):
    path = Path(path)
    if (path.parent != SNAPSHOTS or path.is_symlink() or not path.is_dir()
            or not (COMPLETE_RE.fullmatch(path.name) or PARTIAL_RE.fullmatch(path.name))
            or path == protect):
        raise RuntimeError('Refusing unsafe snapshot removal: ' + str(path))
    if path.resolve().parent != SNAPSHOTS.resolve():
        raise RuntimeError('Snapshot is outside the validated directory')
    # Never traverse a different mounted filesystem. Preserve complete snapshots
    # unless the caller has deliberately selected an older one for retention.
    if path.stat().st_dev != MOUNT.stat().st_dev:
        raise RuntimeError('Snapshot filesystem mismatch')
    log('Removing snapshot: ' + str(path))
    subprocess.run(['rm', '-rf', '--one-file-system', '--', str(path)], check=True)


def cleanup_partials():
    for path in snapshots(partial=True):
        remove_snapshot(path)


def prune_count(keep):
    complete = snapshots()
    newest = complete[-1] if complete else None
    for path in complete[:-keep]:
        remove_snapshot(path, protect=newest)


def make_space(required):
    # The newest complete snapshot is never sacrificed to fit another backup.
    while shutil.disk_usage(MOUNT).free < required:
        complete = snapshots()
        if len(complete) < 2:
            raise RuntimeError('Insufficient backup space even after retention; '
                               'newest completed snapshot preserved.')
        remove_snapshot(complete[0], protect=complete[-1])


def swap_excludes():
    paths = []
    for line in Path('/proc/swaps').read_text().splitlines()[1:]:
        columns = line.split()
        if len(columns) >= 2 and columns[1] == 'file':
            path = columns[0].replace('\\040', ' ')
            if path.startswith('/'):
                paths.append(path)
    return paths


def rsync_command(source, destination, previous=None, boot=False, dry=False,
                  root_excludes=True, extra_excludes=(), checksum=False):
    # rsync 3.5 can try opening nonexistent destination directories when -X
    # accompanies --dry-run/--link-dest. File-size estimation needs no ACL/xattr
    # comparison. The real root copy still preserves both using -aAXH.
    command = ['rsync', '-aH' if (boot or dry) else '-aAXH', '--numeric-ids',
               '--delete', '--stats']
    if not boot:
        command.append('--one-file-system')
    if root_excludes and not boot:
        for pattern in dict.fromkeys(EXCLUDES + swap_excludes()):
            command.append('--exclude=' + pattern)
    for pattern in extra_excludes:
        command.append('--exclude=' + pattern)
    if checksum:
        command.append('--checksum')
    if dry:
        command.append('--dry-run')
    if previous:
        command.append('--link-dest=' + str(previous))
    return command + [str(source), str(destination) + '/']


def transferred_size(output):
    match = re.search(r'^Total transferred file size: ([\d,]+) bytes$', output, re.M)
    if not match:
        raise RuntimeError('Cannot determine rsync space requirement')
    return int(match[1].replace(',', ''))


def estimate(root, boot, previous, source_root='/', source_boot='/boot/firmware/',
             root_excludes=True, extra_excludes=()):
    size = 0
    for source, dest, old, is_boot in [
        (source_root, root, previous / 'root' if previous else None, False),
        (source_boot, boot, previous / 'boot-firmware' if previous else None, True),
    ]:
        size += transferred_size(run(*rsync_command(source, dest, old, is_boot, True,
                                  root_excludes=root_excludes,
                                  extra_excludes=extra_excludes if not is_boot else ())))
    return size


def save_recovery(state):
    RECOVERY.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.recovery-', dir=RECOVERY.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(state, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, RECOVERY)
        # Persist the rename before stopping Docker, including on power loss.
        directory_fd = os.open(RECOVERY.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def recover_services():
    if not RECOVERY.exists():
        return
    state = json.loads(RECOVERY.read_text())
    if state.get('docker_was_active', False) or state.get('schema_version') == 2:
        # In v2 Docker is never stopped. Starting it here only covers a genuine
        # crash during a group's copy and keeps old recovery manifests usable.
        subprocess.run(['systemctl', 'start', 'docker.socket', 'docker.service'], check=True)
        failures = []
        for container in state['running_containers']:
            if not re.fullmatch(r'[0-9a-f]{64}', container):
                raise RuntimeError('Invalid recovery container ID')
            try:
                status = json.loads(run('docker', 'inspect', '--format', '{{json .State}}', container))
                if not status.get('Running') and not status.get('Restarting'):
                    subprocess.run(['docker', 'start', container], check=True)
            except subprocess.CalledProcessError:
                failures.append(container)
        if failures:
            raise RuntimeError('Some containers could not be restarted; recovery manifest retained')
        log('Recovery complete; previously running containers restarted or already running.')
    RECOVERY.unlink()


def docker_inventory():
    ids = run('docker', 'ps', '--all', '--no-trunc', '--quiet').splitlines()
    if not ids:
        raise RuntimeError('No containers found; refusing an empty application plan')
    return {d['Name'].lstrip('/'): d for d in json.loads(run('docker', 'inspect', *ids))}


def system_source(source):
    return any(source == p or source.startswith(p + '/')
               for p in ['/dev', '/proc', '/sys', '/run', '/var/run'])


def plan_groups(config, inventory):
    """Resolve only reviewed mount destinations; fail closed on new writers."""
    if config.get('schema_version') != 1:
        raise RuntimeError('Unsupported backup plan version')
    approved = {tuple(x) for k in ['online_mounts', 'discardable_mounts']
                for x in config.get(k, [])}
    groups, used, paths = [], set(), []
    for definition in config['groups']:
        names = definition['containers']
        if any(n in used for n in names):
            raise RuntimeError('Container assigned to more than one backup group')
        used.update(names)
        for name in names:
            if name not in inventory:
                raise RuntimeError('Configured container missing: ' + name)
            if inventory[name]['State'].get('Restarting'):
                raise RuntimeError('Container is restarting; resolve before backup: ' + name)
        mounts = []
        for name, destination in definition['mounts']:
            if name not in names:
                raise RuntimeError('Mount owner is outside its consistency group')
            mount = next((m for m in inventory[name]['Mounts'] if m['Destination'] == destination), None)
            if not mount or not mount['RW']:
                raise RuntimeError('Expected writable data mount missing: ' + name + ':' + destination)
            source = Path(mount['Source'])
            if (not source.is_absolute() or source in [Path('/'), Path('/home'), Path('/home/abhi'),
                    Path('/home/abhi/Docker'), Path('/var/lib/docker')]
                    or '..' in source.parts or system_source(str(source))):
                raise RuntimeError('Unsafe application data path: ' + str(source))
            if source not in mounts:
                mounts.append(source)
            approved.add((name, destination))
        paths.extend((definition['name'], p) for p in mounts)
        groups.append({'name': definition['name'], 'containers': names, 'paths': mounts})
    # Shared data is only coherent when all writers are in the same group.
    for i, (group, path) in enumerate(paths):
        for other_group, other in paths[i + 1:]:
            if group != other_group and (path == other or path in other.parents or other in path.parents):
                raise RuntimeError('Overlapping data paths cross consistency groups')
    owners = {n: g['name'] for g in groups for n in g['containers']}
    for name, device in inventory.items():
        for mount in device['Mounts']:
            if not mount['RW'] or system_source(mount['Source']):
                continue
            key = (name, mount['Destination'])
            if key in approved:
                continue
            source = Path(mount['Source'])
            shared = [g for g, p in paths if p == source]
            if shared and all(g == owners.get(name) for g in shared):
                continue
            raise RuntimeError('Unclassified writable mount: ' + name + ':' + mount['Destination'])
    return groups


def validate_staging():
    # Excluded from its own source tree to prevent recursive backups.
    if STAGING != Path('/var/lib/pi-settings-backup/staging'):
        raise RuntimeError('Unexpected SSD staging path')
    if STAGING.is_symlink() or STAGING.parent.is_symlink():
        raise RuntimeError('Staging paths must not be symbolic links')
    if STAGING.parent.exists() and STAGING.parent.stat().st_dev != Path('/').stat().st_dev:
        raise RuntimeError('Staging must reside on the root SSD')
    STAGING.mkdir(mode=0o700, parents=True, exist_ok=True)
    STAGING.chmod(0o700)
    (STAGING / 'root').mkdir(exist_ok=True)
    (STAGING / 'boot-firmware').mkdir(exist_ok=True)


def copy_tree(source, destination, *, checksum=False, online=False):
    source = Path(source)
    if source.is_symlink() or not source.is_dir() or source.resolve() != source:
        raise RuntimeError('Data source must be a real directory: ' + str(source))
    destination.mkdir(parents=True, exist_ok=True)
    command = rsync_command(str(source) + '/', destination, root_excludes=False,
                            checksum=checksum)
    # The root-level exclusions above are not relative to these mount roots.
    # HA cache can safely be rebuilt and is especially slow on small media.
    if source == Path('/home/abhi/Docker/HomeAssistant/config'):
        command.insert(1, '--exclude=/.cache/***')
    result = subprocess.run(command, stdout=subprocess.DEVNULL)
    if result.returncode != 0 and not (online and result.returncode == 24):
        raise subprocess.CalledProcessError(result.returncode, command)


def wait_ready(ids, timeout=180):
    deadline = time.monotonic() + timeout
    while True:
        pending = []
        for cid in ids:
            state = json.loads(run('docker', 'inspect', '--format', '{{json .State}}', cid))
            health = state.get('Health', {}).get('Status')
            if not state['Running'] or state.get('Restarting') or health in ['starting', 'unhealthy']:
                pending.append(cid)
        if not pending:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError('Application did not recover in time; check Docker health')
        time.sleep(2)


def stage_group(group, inventory):
    # Bulk copy while online: a possibly inconsistent seed is never published.
    # Final checksummed copy runs with *all* writers stopped and no SD I/O.
    for source in group['paths']:
        copy_tree(source, STAGING / 'root' / source.relative_to('/'), online=True)
    names = [n for n in group['containers'] if inventory[n]['State']['Running']]
    ids = [inventory[n]['Id'] for n in names]
    start_ids = list(reversed(ids))
    began = time.monotonic()
    if ids:
        save_recovery({'schema_version': 2, 'group': group['name'],
                       'running_containers': start_ids})
    try:
        log('Final SSD copy, group: ' + group['name'])
        for cid in ids:
            subprocess.run(['docker', 'stop', '--time', '90', cid], check=True,
                           stdout=subprocess.DEVNULL)
            state = json.loads(run('docker', 'inspect', '--format', '{{json .State}}', cid))
            if state['Running'] or state.get('ExitCode') == 137 or state.get('OOMKilled'):
                raise RuntimeError('Container did not stop cleanly; rejecting backup group')
        for source in group['paths']:
            copy_tree(source, STAGING / 'root' / source.relative_to('/'), checksum=True)
    finally:
        if ids:
            recover_services()
    restarted = time.monotonic()
    wait_ready(start_ids)
    ready = time.monotonic()
    log(f'Group {group["name"]}: stop/copy/restart {restarted-began:.2f}s; ready {ready-began:.2f}s')
    return {'name': group['name'], 'stop_copy_restart_seconds': round(restarted-began, 2),
            'ready_seconds': round(ready-began, 2)}


def stage_backup(groups, inventory):
    validate_staging()
    root, boot = STAGING / 'root', STAGING / 'boot-firmware'
    protected = [str(p) + '/***' for g in groups for p in g['paths']]
    # Dry-run space check against the reusable SSD seed; reserve 5 GiB on root.
    required = estimate(root, boot, None, extra_excludes=protected) + 5 * 1024**3
    data_bytes = sum(int(run('du', '--summarize', '--block-size=1', str(p)).split()[0])
                     for g in groups for p in g['paths'])
    if shutil.disk_usage(STAGING).free < required + data_bytes:
        raise RuntimeError('Insufficient SSD staging space; no services stopped')
    log('Online system seed to SSD; services stay running.')
    command = rsync_command('/', root, extra_excludes=protected)
    result = subprocess.run(command, stdout=subprocess.DEVNULL)
    if result.returncode not in [0, 24]:
        raise subprocess.CalledProcessError(result.returncode, command)
    subprocess.run(rsync_command('/boot/firmware/', boot, boot=True), check=True,
                   stdout=subprocess.DEVNULL)
    # Boot snapshots still need a stable copy; don't run OS updates concurrently.
    timings = [stage_group(group, inventory) for group in groups]
    return timings


def backup():
    validate_mount()
    # Also finish any interrupted service recovery before starting a new backup.
    recover_services()
    cleanup_partials()
    prune_count(2)
    previous_list = snapshots()
    previous = previous_list[-1] if previous_list else None
    inventory = docker_inventory()
    groups = plan_groups(json.loads(PLAN.read_text()), inventory)
    timings = stage_backup(groups, inventory)
    # No application remains stopped during slow destination estimation, copy,
    # retention or sync. The root/boot sources below are stable SSD staging files.
    timestamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H%M%SZ')
    partial = SNAPSHOTS / ('.' + timestamp + '.incomplete')
    complete = SNAPSHOTS / timestamp
    if partial.exists() or complete.exists():
        raise RuntimeError('Snapshot timestamp already exists')
    partial.mkdir(mode=0o700)
    root, boot = partial / 'root', partial / 'boot-firmware'
    root.mkdir(); boot.mkdir()
    try:
        required = estimate(root, boot, previous, str(STAGING/'root')+'/',
                            str(STAGING/'boot-firmware')+'/', root_excludes=False) + MARGIN
        log(f'Estimated changed data plus safety reserve: {required / 1024**3:.2f} GiB')
        make_space(required)
        log('SSD staging complete; SD copy and sync run with applications online.')
        for source, dest, old, is_boot in [
            (str(STAGING/'root')+'/', root, previous / 'root' if previous else None, False),
            (str(STAGING/'boot-firmware')+'/', boot, previous / 'boot-firmware' if previous else None, True),
        ]:
            subprocess.run(rsync_command(source, dest, old, is_boot, root_excludes=False),
                           check=True, env={**os.environ, 'LC_ALL': 'C'})
        (partial / 'backup-info.txt').write_text(
            f'created_utc={timestamp}\nhostname={run("hostname")}\n'
            f'root_uuid={run("findmnt", "-n", "-o", "UUID", "/")}\n'
            'swap_excluded=true\nmethod=ssd-staging-per-application\n')
        (partial / 'application-consistency.json').write_text(json.dumps(timings, indent=2))
        subprocess.run(['sync', '-f', str(partial)], check=True)
        partial.rename(complete)
        prune_count(2)
        log('Backup completed: ' + str(complete))
    except BaseException:
        # Never retain an incomplete copy that can fill the backup medium.
        # A completed snapshot is never removed here, even if recovery fails.
        if partial.exists():
            remove_snapshot(partial)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recover', action='store_true')
    parser.add_argument('--cleanup-only', action='store_true')
    parser.add_argument('--plan', action='store_true', help='Read-only application plan; no sudo needed')
    args = parser.parse_args()
    if args.plan:
        plan = PLAN if PLAN.exists() else Path(__file__).with_name('pi-settings-backup-plan.json')
        config = json.loads(plan.read_text())
        groups = plan_groups(config, docker_inventory())
        print(json.dumps([{**g, 'paths': [str(p) for p in g['paths']]} for g in groups], indent=2))
        return
    if os.geteuid() != 0:
        parser.error('Run through sudo or the system backup service')
    os.environ['LC_ALL'] = 'C'
    os.umask(0o077)
    # SIGTERM must execute the recovery finally block as well as normal errors.
    def terminate(signum, frame):
        raise SystemExit(128 + signum)
    signal.signal(signal.SIGTERM, terminate)
    with open('/run/lock/pi-settings-backup.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.recover:
            recover_services()
        elif args.cleanup_only:
            validate_mount()
            cleanup_partials()
            log(f'Free backup space: {shutil.disk_usage(MOUNT).free / 1024**3:.2f} GiB')
            log('Completed snapshots retained: ' + ', '.join(p.name for p in snapshots()))
        else:
            backup()


if __name__ == '__main__':
    main()
