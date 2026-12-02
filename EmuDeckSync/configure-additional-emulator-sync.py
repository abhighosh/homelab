#!/usr/bin/env python3
"""Add isolated save/profile shares without changing existing emulator shares.

Run as gaming on Desktop or the Syncthing owner on NAS. Credentials stay local.
"""
import argparse
import copy
import datetime
import json
import os
from pathlib import Path
import urllib.request
import xml.etree.ElementTree as ET


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('role', choices=['desktop', 'nas'])
    args = parser.parse_args()
    config_path = Path.home() / '.local/state/syncthing/config.xml'
    key = ET.parse(config_path).getroot().findtext('gui/apikey')

    def api(endpoint, value=None):
        data = None if value is None else json.dumps(value).encode()
        request = urllib.request.Request(
            'http://127.0.0.1:8384/rest/' + endpoint, data=data,
            headers={'X-API-Key': key, 'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=30) as response:
            content = response.read()
            return json.loads(content) if content else None

    config = api('config')
    by_name = {d['name']: d['deviceID'] for d in config['devices']}
    names = ['ubuntu-nas', 'ubuntu-desktop']
    if args.role == 'nas':
        names.append('Windows-Gaming-PC')
    devices = [{'deviceID': by_name[n], 'introducedBy': '', 'encryptionPassword': ''}
               for n in names]
    base = (Path('/srv/emulation/storage/additional-emulator') if args.role == 'nas'
            else Path.home() / 'Emulation/storage/additional-emulator')
    wanted = [
        ('saves', 'user/save', 'eden-saves'),
        ('profiles', 'system/save/8000000000000010/su/avators', 'eden-profiles'),
    ]
    existing = {f['id']: f for f in config['folders']}
    prepared = []
    for suffix, relative, template in wanted:
        folder = copy.deepcopy(existing[template])
        folder.update(id='additional-emulator-' + suffix,
                      label='Additional Emulator ' + suffix.title(),
                      path=str(base / 'nand' / relative), devices=devices,
                      type='sendreceive', paused=False, maxConflicts=10)
        current = existing.get(folder['id'])
        if current and (current['path'] != folder['path'] or current['devices'] != devices):
            raise RuntimeError('Existing isolated share requires review')
        if args.role == 'desktop' and not Path(folder['path']).is_dir():
            raise RuntimeError('Prepared local data is missing')
        if args.role == 'nas' and not current and Path(folder['path']).exists():
            raise RuntimeError('NAS destination already exists; review before merging')
        prepared.append(folder)

    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = Path.home() / '.local/state/syncthing/manual-backups' / ('additional-emulator-' + stamp)
    backup.mkdir(parents=True, mode=0o700)
    backup_file = backup / 'config.json'
    fd = os.open(backup_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as output:
        json.dump(config, output)
    for folder in prepared:
        path = Path(folder['path'])
        path.mkdir(parents=True, exist_ok=True)
        (path / '.stfolder').mkdir(exist_ok=True)
        if folder['id'] not in existing:
            api('config/folders', folder)
    after = {f['id']: f for f in api('config/folders')}
    untouched = all(after[fid] == f for fid, f in existing.items())
    if not untouched:
        raise RuntimeError('Existing configuration changed concurrently; review needed')
    print(json.dumps({'role': args.role, 'sharesReady': [f['id'] for f in prepared],
                      'existingSharesUnchanged': untouched, 'windowsOffered': args.role == 'nas',
                      'brickOrDeckShared': False, 'restartRequired': api('config/restart-required')}))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('Configuration stopped: ' + type(error).__name__ + '. Private details withheld.')
        raise SystemExit(1)
