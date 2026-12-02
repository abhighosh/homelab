"""Prepare, preview, enable or disable the reversible Bedroom / Snug trial.

Run inside homeassistant: python /config/packages/echo_camera_snapshot_trial.py
disable is the instant rollback; remove also deletes only trial-created items.
"""
import argparse
import asyncio
import fcntl
import json
from pathlib import Path

import aiohttp

from echo_camera_auto_view import (REGISTRY, STORE, save, silent_view,
                                   safe_to_open, owns_view)
from echo_camera_snapshots import (ROOT, SETTINGS, SLOTS, reset, SnapshotStrip,
                                   provision_view)


async def main(args):
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    settings = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
    if args.action in ('enable', 'disable'):
        if args.action == 'enable' and not (settings.get('view') or settings.get('devices')):
            raise RuntimeError('Prepare and preview before enabling')
        settings['enabled'] = args.action == 'enable'
        save(SETTINGS, settings)
        print('Automatic snapshot views: ' + args.action + 'd')
        return
    if settings.get('version') == 2 and args.action in ('prepare', 'remove'):
        raise RuntimeError('Production rollout is active; use echo_camera_snapshot_setup.py (disable restores live-only)')
    auth = json.loads(Path('/config/.storage/auth').read_text())['data']
    owner = next(u['id'] for u in auth['users'] if u.get('is_owner'))
    refresh = next(t for t in auth['refresh_tokens'] if t['user_id'] == owner
                   and t.get('token_type') == 'normal')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
        async with session.post('http://127.0.0.1:8123/auth/token', data={
                'grant_type': 'refresh_token', 'refresh_token': refresh['token'],
                'client_id': refresh['client_id']}) as response:
            response.raise_for_status()
            headers = {'Authorization': 'Bearer ' + (await response.json())['access_token']}

        async def ha(method, path, data=None):
            async with session.request(method, 'http://127.0.0.1:8123/api/' + path,
                                       headers=headers, json=data) as response:
                response.raise_for_status()
                return await response.json()

        admin = json.loads(REGISTRY.read_text())['echo_show_1']
        base = (await ha('GET', 'states/' + admin['admin_sensor']))['state'].rstrip('/')
        if base in ('unknown', 'unavailable'):
            raise RuntimeError('Bedroom admin unavailable')
        kh = {'Authorization': 'Bearer ' + admin['token']}

        async def api(path, data=None):
            async with session.request('GET' if data is None else 'POST',
                                       base + '/api/' + path, headers=kh,
                                       json=data) as response:
                response.raise_for_status()
                result = await response.json()
                if result.get('ok') is False:
                    raise RuntimeError('Kiosk command rejected: ' + path)
                return result.get('data', result)

        if (await api('fleet/identity'))['id'] != admin['kiosk_id']:
            raise RuntimeError('Identity mismatch')

        async def state():
            async with session.ws_connect(base + '/api/ws', params={'token': admin['token']}) as ws:
                async with asyncio.timeout(5):
                    while True:
                        msg = await ws.receive_json()
                        if msg.get('type') == 'state':
                            return msg.get('device', msg)

        if args.action == 'prepare':
            before = await api('commands/cameraGetConfig', {})
            backup = ROOT / 'kiosk-before.json'
            if not backup.exists():
                save(backup, before)
            reset()
            entries = await ha('GET', 'config/config_entries/entry')
            states = await ha('GET', 'states')
            entities, entry_ids = [], []
            for index in range(1, SLOTS + 1):
                name = f'Echo detection trial {index}'
                entry = next((e for e in entries if e['domain'] == 'local_file'
                              and e['title'] == name), None)
                if entry is None:
                    flow = await ha('POST', 'config/config_entries/flow',
                                    {'handler': 'local_file', 'show_advanced_options': True})
                    result = await ha('POST', 'config/config_entries/flow/' + flow['flow_id'],
                                      {'name': name, 'file_path': str(ROOT / f'{index}.jpg')})
                    if result.get('type') != 'create_entry':
                        raise RuntimeError('Local File camera setup failed')
                    entry = result['result']
                    await asyncio.sleep(.25)
                    states = await ha('GET', 'states')
                entity = next(s['entity_id'] for s in states
                              if s['entity_id'].startswith('camera.')
                              and s['attributes'].get('friendly_name') == name)
                entities.append(entity)
                entry_ids.append(entry['entry_id'])
            live = await silent_view(api, 'snug')
            view = await provision_view(api, live, entities)
            # The previous six-tile experiment used four extra Local File
            # cameras. Remove only its recorded entries/sources, after the
            # revised view no longer references them.
            obsolete = set(settings.get('entities', [])) - set(entities)
            for source in before['cameras']:
                if source.get('entityId') in obsolete:
                    await api('commands/cameraDeleteSource', {'id': source['id']})
            for entry_id in set(settings.get('entries', [])) - set(entry_ids):
                await ha('DELETE', 'config/config_entries/entry/' + entry_id)
            settings.update(enabled=False, entities=entities, entries=entry_ids, view=view)
            save(SETTINGS, settings)
            print(json.dumps({'prepared': True, 'enabled': False, 'entities': entities,
                              'scope': 'Snug / Master Bedroom only'}))
        elif args.action == 'status':
            print(json.dumps({'enabled': settings.get('enabled', False),
                              'entities': settings.get('entities', []),
                              'camera_state': (await state()).get('cameraView')}))
        elif args.action == 'cleanup-replay':
            config = await api('commands/cameraGetConfig', {})
            for view in config['views']:
                if view['name'] == 'Snapshot trial · Recorded test':
                    await api('commands/cameraDeleteView', {'id': view['id']})
            for server in config['servers']:
                if server['name'] == 'Snapshot trial replay':
                    await api('commands/cameraDeleteServer', {'id': server['id']})
            print('Temporary replay view, server and source removed')
        elif args.action == 'logs':
            async with session.get(base + '/api/logs', headers=kh) as response:
                logs = await response.json()
                if isinstance(logs, dict):
                    logs = logs.get('logs', logs.get('entries', []))
                import re
                for line in logs[-400:]:
                    text = json.dumps(line)
                    if any(word in text.lower() for word in ('mjpeg', 'camera', 'relay')):
                        print(re.sub(r'https?[^\s"\\]+', '[URL]', text))
        elif args.action == 'preview':
            if settings.get('version') == 2:
                settings = settings['devices']['echo_show_1'] | {
                    'view': settings['devices']['echo_show_1']['views']['snug']}
            directory = Path(settings.get('root', ROOT))
            lock = (STORE / 'echo_show_1.lock').open('a')
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            original = await state()
            if not safe_to_open(original):
                raise RuntimeError('Camera, intercom or media view already open')
            if (await ha('GET', 'states/input_boolean.echo_show_1_guest_mode'))['state'] != 'off':
                raise RuntimeError('Bedroom is in guest mode')
            view = settings['view']
            reset(directory)
            if args.replay:
                config = await api('commands/cameraGetConfig', {})
                server = next((s for s in config['servers'] if s['name'] == 'Snapshot trial replay'), None)
                if server is None:
                    server = await api('commands/cameraPutServer', {
                        'name': 'Snapshot trial replay', 'baseUrl': 'http://192.168.0.10:1986'})
                source = next((c for c in config['cameras'] if c.get('serverId') == server['id']
                               and c.get('streamName') == 'replay'), None)
                if source is None:
                    source = await api('commands/cameraPutSource', {
                        'name': 'Recorded test — not live', 'kind': 'go2rtc',
                        'serverId': server['id'], 'streamName': 'replay'})
                trial_view = next(v for v in config['views'] if v['id'] == view)
                existing = next((v for v in config['views'] if v['name'] == 'Snapshot trial · Recorded test'), None)
                data = {'name': 'Snapshot trial · Recorded test', 'grid': 2,
                        'cameraIds': [source['id']] + trial_view['cameraIds'][1:],
                        'showCameraNames': True}
                if existing:
                    data['id'] = existing['id']
                view = (await api('commands/cameraPutView', data))['id']
            save(ROOT / 'preview-lease.json', {'view': view, 'active': True})
            strip = SnapshotStrip(directory)
            pulse = asyncio.create_task(strip.pulse())
            try:
                await api('commands/screenOn', {})
                await api('commands/stopScreensaver', {})
                await api('commands/showCameraView', {'viewId': view})
                for index in range(1, 6):
                    await asyncio.sleep(2)
                    if not owns_view(await state(), view):
                        print('User dismissed preview')
                        return
                    await asyncio.to_thread(strip.add, (ROOT / 'replay' / f'{index}.jpg').read_bytes())
                await asyncio.sleep(2)
                async with session.get(base + '/api/screenshot', headers=kh) as response:
                    response.raise_for_status()
                    (ROOT / 'trial-preview.jpg').write_bytes(await response.read())
                await asyncio.sleep(3)
                print(json.dumps({'preview': 'finished', 'snapshots': strip.count,
                                  'screenshot': str(ROOT / 'trial-preview.jpg')}))
            finally:
                pulse.cancel()
                await asyncio.gather(pulse, return_exceptions=True)
                if owns_view(await state(), view):
                    await api('commands/hideCameraView', {})
                    if original.get('screensaverActive'):
                        await api('commands/startScreensaver', {})
                save(ROOT / 'preview-lease.json', {'view': view, 'active': False})
                reset(directory)
                lock.close()
        elif args.action == 'remove':
            settings['enabled'] = False
            save(SETTINGS, settings)
            backup = json.loads((ROOT / 'kiosk-before.json').read_text())
            config = await api('commands/cameraGetConfig', {})
            for field, command in [('views', 'cameraDeleteView'), ('cameras', 'cameraDeleteSource'),
                                   ('servers', 'cameraDeleteServer')]:
                before_ids = {item['id'] for item in backup[field]}
                for item in config[field]:
                    # Strict trial names + absent before trial; preserve all others.
                    if item['id'] not in before_ids and (item['name'].startswith('Snapshot trial')
                            or item['name'].startswith('Detection ')
                            or item['name'] in ('Snug · Snapshot trial', 'Snug · Detection snapshot',
                                                'Recorded test — not live')):
                        await api('commands/' + command, {'id': item['id']})
            for entry_id in settings.get('entries', []):
                await ha('DELETE', 'config/config_entries/entry/' + entry_id)
            reset()
            save(SETTINGS, {'enabled': False})
            print('Trial views and HA cameras removed; original views preserved')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'preview', 'enable', 'disable', 'status',
                                         'remove', 'logs', 'cleanup-replay'])
    parser.add_argument('--replay', action='store_true')
    asyncio.run(main(parser.parse_args()))
