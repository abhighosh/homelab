"""Provision standard two-pane automatic camera views, or switch to live-only.

Inside homeassistant: python /config/packages/echo_camera_snapshot_setup.py setup
disable is an immediate live-only rollback for subsequent alerts.
"""
import argparse
import asyncio
import json
from pathlib import Path

from echo_camera_auto_view import CAMERAS, REGISTRY, save, silent_view, enrolled_devices
from echo_camera_snapshots import ROOT, SETTINGS, reset, provision_view, snapshot_view_matches

NAMES = {'garage': 'Garage', 'living_room_side': 'Living-room side',
         'kitchen': 'Kitchen', 'living_room_back': 'Living-room back',
         'snug': 'Snug', 'nest': 'Outside'}


def local_template(config, entity):
    """Copy the shared camera template, rebinding generated stills locally."""
    result = json.loads(json.dumps(config))
    for source in result.get('cameras', []):
        if source.get('entityId', '').startswith('camera.echo_automatic_snapshot_'):
            source['entityId'] = entity
    return result


def camera_template(export, *, allow_redacted=False):
    """Use the authenticated full export, never cameraGetConfig's redacted view."""
    config = export['settings']['camera.config']
    config = json.loads(config) if isinstance(config, str) else json.loads(json.dumps(config))
    for server in config.get('servers', []):
        if not allow_redacted and server.get('passwordSet') and not server.get('password'):
            raise ValueError('Refusing a redacted camera credential template')
        server.pop('passwordSet', None)  # UI metadata is not a saved credential.
    return config


def local_camera_profiles(profiles):
    result = json.loads(json.dumps(profiles))
    for profile in result:
        if profile['name'] == 'Echo Shows':
            profile['excluded'] = sorted(set(profile.get('excluded', [])) | {'camera.config'})
    return result


async def main(action, selected=None, sync_template=False):
    import aiohttp
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    settings = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
    if action in ('enable', 'disable'):
        if action == 'enable' and settings.get('version') != 2:
            raise RuntimeError('Run setup first')
        settings['enabled'] = action == 'enable'
        save(SETTINGS, settings)
        print('Two-pane automatic camera views: ' + ('enabled' if settings['enabled'] else 'disabled (live-only)'))
        return
    registry = json.loads(REGISTRY.read_text())
    keys = enrolled_devices(registry)
    if selected and selected not in keys:
        raise ValueError('Device must be enrolled in kiosk-admin.json first')
    targets = (selected,) if selected else keys
    auth = json.loads(Path('/config/.storage/auth').read_text())['data']
    owner = next(u['id'] for u in auth['users'] if u.get('is_owner'))
    refresh = next(t for t in auth['refresh_tokens'] if t['user_id'] == owner
                   and t.get('token_type') == 'normal')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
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

        entries = await ha('GET', 'config/config_entries/entry')
        async def connection(key):
            admin = registry[key]
            base = (await ha('GET', 'states/' + admin['admin_sensor']))['state'].rstrip('/')
            if base in ('unknown', 'unavailable'):
                raise RuntimeError(key + ' remote administration unavailable; existing configuration retained')
            kh = {'Authorization': 'Bearer ' + admin['token']}

            async def api(path, data=None, method=None):
                async with session.request(method or ('GET' if data is None else 'POST'),
                        base + '/api/' + path, headers=kh, json=data) as response:
                    response.raise_for_status()
                    result = await response.json()
                    if result.get('ok') is False:
                        raise RuntimeError(key + ': native command rejected')
                    return result.get('data', result)

            if (await api('fleet/identity'))['id'] != admin['kiosk_id']:
                raise RuntimeError('Kiosk identity mismatch')
            return api

        leader = await connection('echo_show_1')
        template = (camera_template(await leader('config/export')) if action == 'setup'
                    else await leader('commands/cameraGetConfig', {}))
        if action == 'setup':
            values = {s['key']: s.get('value') for s in (await leader('settings'))['settings']}
            profiles = json.loads(values['fleet.profiles'])
            updated = local_camera_profiles(profiles)
            if updated != profiles:
                save(ROOT / 'fleet-before-local-cameras.json', profiles)
                await leader('settings', {'fleet.profiles': json.dumps(updated)}, method='PATCH')
            # Drain a previous in-flight settings push before localising views.
            await leader('commands/fleetSyncNow', {})
        devices = dict(settings.get('devices', {}))
        for key in targets:
            api = leader if key == 'echo_show_1' else await connection(key)
            config = await api('commands/cameraGetConfig', {})
            if action == 'status':
                configured = settings.get('devices', {}).get(key, {})
                valid = {v['id']: v for v in config['views']}
                matched = sum(view in valid and valid[view].get('grid') == 2
                              and valid[view].get('showCameraNames') is True
                              and len(valid[view]['cameraIds']) == 2
                              and snapshot_view_matches(config, view, (configured.get('entities') or [''])[0])
                              for view in configured.get('views', {}).values())
                print(json.dumps({'device': key, 'enabled': settings.get('enabled', False),
                                  'verified_two_pane_views': matched,
                                  'auto_view_toggles': {c: (await ha('GET', 'states/input_boolean.echo_' + c + '_auto_view'))['state'] for c in CAMERAS}}))
                continue
            directory = ROOT / key
            directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            backup = directory / 'kiosk-before.json'
            if not backup.exists():
                save(backup, config)
            # Do not disturb an active automatic/manual view while preparing.
            state = await api('commands/getCameraViewState', {})
            if state.get('active'):
                raise RuntimeError(key + ' camera view is open; retry setup after closing it')
            values = {s['key']: s.get('value') for s in (await api('settings'))['settings']}
            profiles = json.loads(values['fleet.profiles'])
            updated = local_camera_profiles(profiles)
            if updated != profiles:
                await api('settings', {'fleet.profiles': json.dumps(updated)}, method='PATCH')
            reset(directory)
            name = 'Echo automatic snapshot · ' + key
            entry = next((e for e in entries if e['domain'] == 'local_file'
                          and e['title'] == name), None)
            if entry is None:
                flow = await ha('POST', 'config/config_entries/flow', {'handler': 'local_file'})
                result = await ha('POST', 'config/config_entries/flow/' + flow['flow_id'],
                                  {'name': name, 'file_path': str(directory / '1.jpg')})
                if result.get('type') != 'create_entry':
                    raise RuntimeError('Local File camera setup failed')
                entry = result['result']
                await asyncio.sleep(.3)
            states = await ha('GET', 'states')
            entity = next(s['entity_id'] for s in states
                          if s['entity_id'].startswith('camera.')
                          and s['attributes'].get('friendly_name') == name)
            missing = set(CAMERAS.values()) - {v['id'] for v in config['views']}
            if key != 'echo_show_1' and (sync_template or missing):
                if missing and config['cameras'] and not sync_template:
                    raise RuntimeError('Partial camera configuration; use --sync-template to explicitly refresh from leader')
                await api('settings', {'camera.config': json.dumps(local_template(template, entity))}, method='PATCH')
            for attempt in range(2):
                views = {}
                for camera in CAMERAS:
                    live = await silent_view(api, camera)
                    views[camera] = await provision_view(api, live, [entity],
                                                         camera_name=NAMES[camera], production=True)
                after = await api('commands/cameraGetConfig', {})
                if all(snapshot_view_matches(after, view, entity) for view in views.values()):
                    break
                await asyncio.sleep(2)
            else:
                raise RuntimeError('Local dual-view verification failed; previous manifest retained')
            devices[key] = {'root': str(directory), 'entities': [entity],
                            'entries': [entry['entry_id']], 'views': views,
                            'created_views': list({v['id'] for v in after['views']} - {v['id'] for v in config['views']}),
                            'created_sources': list({c['id'] for c in after['cameras']} - {c['id'] for c in config['cameras']})}
            print(json.dumps({'device': key, 'prepared_views': len(views), 'snapshot_entity': entity}), flush=True)
        if action == 'setup':
            # Activate only when all requested devices are fully provisioned.
            backup = ROOT / 'pre-rollout.json'
            if not backup.exists():
                save(backup, settings)
            save(SETTINGS, {'version': 2, 'enabled': True, 'devices': devices})
            print('Two-pane automatic views enabled for enrolled Echos; existing camera toggles unchanged')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['setup', 'status', 'enable', 'disable'])
    parser.add_argument('--device', help='Provision one enrolled echo_show_N')
    parser.add_argument('--sync-template', action='store_true', help='Explicitly refresh follower camera definitions from the leader')
    args = parser.parse_args()
    asyncio.run(main(args.action, args.device, args.sync_template))
