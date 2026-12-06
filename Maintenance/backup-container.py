#!/usr/bin/env python3
"""Stopped, application-scoped backups for reviewed container maintenance.

Usage: backup-container.py CONTAINER /data [/other/app/data ...]
Only the explicitly named in-container data paths are archived. No host system
mounts, Docker sockets, environment variables or recordings are backed up.
"""
import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def run(*args, **kwargs):
    return subprocess.check_output(args, text=True, **kwargs)


name, *paths = sys.argv[1:]
if not paths or any(not p.startswith('/') or p == '/' for p in paths):
    raise SystemExit('Specify explicit absolute application-data paths, not /.')
details = json.loads(run('docker', 'inspect', name))[0]
stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
dest = Path('/home/abhi/Docker/Maintenance/backups') / (name + '-' + stamp)
dest.mkdir(parents=True, mode=0o700)
os.chmod(dest, 0o700)
metadata = {'container': name, 'image': details['Config']['Image'],
            'image_id': details['Image'], 'paths': paths,
            'created_utc': stamp, 'mounts': [m for m in details['Mounts']
                if any(p == m['Destination'] or p.startswith(m['Destination'] + '/')
                       or m['Destination'].startswith(p + '/') for p in paths)]}
(dest / 'rollback.json').write_text(json.dumps(metadata, indent=2) + '\n')
os.chmod(dest / 'rollback.json', 0o600)
for index, filename in enumerate(details['Config'].get('Labels', {}).get(
        'com.docker.compose.project.config_files', '').split(',')):
    if filename and Path(filename).is_file():
        shutil.copy2(filename, dest / (str(index) + '-' + Path(filename).name))
was_running = details['State']['Running']
try:
    if was_running:
        print(run('docker', 'stop', '--timeout', '90', name).strip(), 'stopped', flush=True)
    # Mount only the selected application paths. Inheriting every volume also
    # inherits unrelated recording disks/caches; Docker can reject a stopped
    # container's tmpfs through --volumes-from (as with Frigate's /tmp/cache).
    mounts = []
    for mount in metadata['mounts']:
        if mount['Type'] not in ('bind', 'volume'):
            raise RuntimeError('Selected backup data must use a persistent bind or volume')
        source = mount['Source'] if mount['Type'] == 'bind' else mount['Name']
        mounts += ['--mount', 'type=' + mount['Type'] + ',src=' + source
                   + ',dst=' + mount['Destination'] + ',readonly']
    if not mounts:
        raise RuntimeError('No persistent application-data mounts matched the requested paths')
    # Reuse the existing application's image; tar is required in that image.
    run('docker', 'run', '--rm', '--network', 'none', *mounts,
        '--mount', 'type=bind,src=' + str(dest) + ',dst=/maintenance-backup',
        '--entrypoint', '/bin/sh', details['Image'], '-c',
        'umask 077; tar -czf /maintenance-backup/data.tar.gz "$@"', 'backup', *paths)
    run('docker', 'run', '--rm', '--network', 'none',
        '--mount', 'type=bind,src=' + str(dest) + ',dst=/maintenance-backup,readonly',
        '--entrypoint', '/bin/sh', details['Image'], '-c',
        'gzip -t /maintenance-backup/data.tar.gz && tar -tzf /maintenance-backup/data.tar.gz >/dev/null')
    print('Verified backup:', dest, flush=True)
finally:
    if was_running:
        print(run('docker', 'start', name).strip(), 'restarted', flush=True)
