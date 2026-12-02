"""Enroll the replacement Kitchen Show 8 without reading HA's login store.

Uses the approved existing kiosk credentials for the new device. HA registry
changes require an explicitly supplied temporary administrator token on stdin.
Credentials and enrollment checkpoints stay in the existing private store.
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys

from echo_guest_controller import save_private
from echo_fleet_provision import shared_settings
from echo_camera_snapshot_setup import camera_template, local_template

STORE = Path('/config/echo-guest')
KEY = 'echo_show_7'
NAME = 'Kitchen - Echo Show 8'


async def main(action):
    import aiohttp
    access = json.loads((STORE / 'show8-access.json').read_text())
    registry = json.loads((STORE / 'kiosk-admin.json').read_text())
    leader = registry['echo_show_1']
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
        async def api(device, path, data=None, method=None):
            base = device.get('url') or device['last_url']
            async with session.request(method or ('POST' if data is not None else 'GET'),
                    base.rstrip('/') + '/api/' + path, json=data,
                    headers={'Authorization': 'Bearer ' + device['token']}) as response:
                response.raise_for_status()
                result = await response.json()
                if isinstance(result, dict):
                    if result.get('ok') is False or result.get('rejected') or result.get('errors'):
                        rejected = result.get('rejected') or []
                        keys = [k for k in rejected if isinstance(k, str) and isinstance(data, dict) and k in data]
                        raise RuntimeError('Native request rejected: ' + path +
                                           (' (keys: ' + ', '.join(keys) + ')' if keys else ''))
                    return result.get('data', result)
                return result

        source = (await api(leader, 'config/export'))['settings']
        profile = next(p for p in json.loads(source['fleet.profiles']) if p['name'] == 'Echo Shows')
        current = (await api(access, 'config/export'))['settings']
        identity = current['fleet.id']
        if access.get('kiosk_id') and access['kiosk_id'] != identity:
            raise RuntimeError('New device identity changed; refusing to overwrite it')
        access.update(kiosk_id=identity, key=KEY, name=NAME, room='Kitchen')
        save_private(STORE / 'show8-access.json', access)

        if action == 'configure':
            if current.get('device.name') != NAME:
                raise RuntimeError('Unexpected device name; refusing to clone configuration')
            source_defs = (await api(leader, 'settings'))['settings']
            new_defs = {d['key']: d for d in (await api(access, 'settings'))['settings']}
            patch = {k: v for k, v in shared_settings(source_defs, source, profile).items()
                     if k in new_defs and not new_defs[k].get('perDevice')}
            # New builds may narrow select choices; keep the new default rather
            # than repeatedly sending a retired option from the older leader.
            unsupported = [k for k, v in patch.items() if 'options' in new_defs[k]
                           and v not in new_defs[k]['options']]
            for key in unsupported:
                patch.pop(key)
            if unsupported:
                print('Kept new defaults for unsupported choices: ' + ', '.join(unsupported), flush=True)
            widgets = json.loads(source.get('screensaver.widgets') or '[]')
            for widget in widgets:
                if widget.get('config', {}).get('entity') == 'sensor.echo_show_1_screensaver_music':
                    widget['config']['entity'] = 'sensor.echo_show_7_screensaver_music'
            cameras = local_template(camera_template({'settings': source}),
                                     'camera.echo_automatic_snapshot_7')
            patch.update({
                'device.name': NAME, 'esphome.node_name': 'ks-echo-show-7',
                'esphome.enabled': True, 'remote.enabled': True,
                'remote.fleet_discovery': True, 'screen.orientation': 'landscape',
                'ha.url': source['ha.url'], 'ha.token': source['ha.token'],
                'sendspin.enabled': True, 'sendspin.ma_url': source['sendspin.ma_url'],
                'sendspin.ma_token': source['sendspin.ma_token'],
                'sendspin.player_source': '', 'sendspin.player': '', 'sendspin.player_name': '',
                'fleet.profiles': source['fleet.profiles'],
                'camera.config': json.dumps(cameras),
                'screensaver.widgets': json.dumps(widgets),
                'screensaver.enabled': source['screensaver.enabled'],
                'kiosk.pin': '', 'kiosk.enabled': source['kiosk.enabled'],
                'ha.kiosk_mode': True, 'ha.kiosk_hide_sidebar': True,
                'ha.kiosk_hide_header': False, 'kiosk.disable_status_bar': True,
                # Voice is enabled only after its own HA satellite is enrolled.
                'voice.enabled': False,
                'browser.start_url': source['browser.start_url'],
            })
            await api(access, 'settings', patch, 'PATCH')
            print('Dashboard, local music and authenticated camera template configured', flush=True)
            return

        if action == 'pair':
            existing = await api(access, 'commands/fleetFollowerStatus', {})
            if existing.get('leaderId') or existing.get('leader') or existing.get('paired'):
                print('Follower already has a fleet relationship; inspect before changing it')
                return
            from urllib.parse import urlsplit
            address = urlsplit(access['url']).hostname
            await api(leader, 'commands/fleetLookup', {'address': address, 'port': 2324})
            await api(leader, 'commands/fleetInvite', {'id': identity,
                       'address': address, 'port': 2324, 'profile': profile['id']})
            await api(access, 'commands/fleetAccept', {})
            await api(leader, 'commands/fleetSyncNow', {'id': identity})
            access['paired'] = True
            save_private(STORE / 'show8-access.json', access)
            print('Paired to Echo Shows fleet profile', flush=True)
            return

        if action == 'status':
            info = await api(access, 'info')
            print(json.dumps({k: info.get(k) for k in ('name', 'model', 'appVersion',
                   'currentUrl', 'screenWidth', 'screenHeight', 'screenDensity')}, indent=2))
            print('Fleet status:', json.dumps(await api(access, 'commands/fleetFollowerStatus', {})))
            return

        if action in ('integrate', 'finish', 'inspect', 'voice-reload'):
            token = sys.stdin.read().strip()
            if not token:
                raise RuntimeError('Temporary HA administrator token required on stdin')
            async def ws(command):
                async with session.ws_connect(source['ha.url'].rstrip('/') + '/api/websocket') as socket:
                    await socket.receive_json()
                    await socket.send_json({'type': 'auth', 'access_token': token})
                    if (await socket.receive_json()).get('type') != 'auth_ok':
                        raise RuntimeError('HA administrator token rejected')
                    await socket.send_json({'id': 1, **command})
                    while True:
                        result = await socket.receive_json()
                        if result.get('id') == 1:
                            if not result.get('success'):
                                raise RuntimeError('HA command rejected: ' + command['type'])
                            return result['result']
            async def ha(path, data=None):
                async with session.request('POST' if data is not None else 'GET',
                        source['ha.url'].rstrip('/') + '/api/' + path,
                        headers={'Authorization': 'Bearer ' + token}, json=data) as response:
                    response.raise_for_status()
                    return await response.json()
            user = await ws({'type': 'auth/current_user'})
            if not user.get('is_admin'):
                raise RuntimeError('Provided HA account is not an administrator')
            if action == 'voice-reload':
                await ha('config/config_entries/entry/' + access['config_entry'] + '/reload', {})
                print('Reloaded only the new Show integration to discover its enabled voice controls')
                return
            if action == 'inspect':
                entities = await ws({'type': 'config/entity_registry/list'})
                print(json.dumps([{k: e.get(k) for k in ('entity_id', 'original_name', 'disabled_by')}
                                  for e in entities if e.get('device_id') == access['ha_device']
                                  and e['entity_id'].startswith(('light.', 'assist_satellite.'))], indent=2))
                states = await ha('states')
                wanted = {'input_select.echo_show_7_owner_media_player',
                          'sensor.echo_show_7_screensaver_music', 'media_player.echo_show_7',
                          'input_boolean.echo_show_7_guest_mode', 'light.echo_show_7_screen', access['admin_sensor']}
                print(json.dumps([{'entity': x['entity_id'], 'state': x['state']}
                                  for x in states if x['entity_id'] in wanted]))
                return
            if action == 'finish':
                check = await ha('config/core/check_config', {})
                if check.get('result') != 'valid':
                    raise RuntimeError('HA configuration validation failed; nothing reloaded')
                for domain in ('input_boolean', 'input_select', 'input_text', 'template', 'script'):
                    await ha('services/' + domain + '/reload', {})
                await ha('services/homeassistant/reload_core_config', {})
                await ha('services/input_select/select_option', {
                    'entity_id': 'input_select.echo_show_7_owner_media_player',
                    'option': NAME})
                directory = STORE / 'auto-camera/snapshots' / KEY
                from echo_camera_snapshots import reset, SETTINGS, provision_view, snapshot_view_matches
                from echo_camera_auto_view import CAMERAS, silent_view
                from echo_camera_snapshot_setup import NAMES
                entries = await ha('config/config_entries/entry')
                title = 'Echo automatic snapshot · ' + KEY
                entry = next((e for e in entries if e['domain'] == 'local_file' and e['title'] == title), None)
                if entry is None:
                    reset(directory)
                    flow = await ha('config/config_entries/flow', {'handler': 'local_file'})
                    flow = await ha('config/config_entries/flow/' + flow['flow_id'],
                                    {'name': title, 'file_path': str(directory / '1.jpg')})
                    if flow.get('type') != 'create_entry':
                        raise RuntimeError('Snapshot camera setup requires review')
                    entry = flow['result']
                states = await ha('states')
                entity = next((s['entity_id'] for s in states if s['entity_id'].startswith('camera.')
                               and s['attributes'].get('friendly_name') == title), None)
                if entity is None:
                    raise RuntimeError('Snapshot camera is not ready yet; retry finish')
                async def native(path, data=None, method=None):
                    return await api(access, path, data, method)
                views = {}
                for camera in CAMERAS:
                    live = await silent_view(native, camera)
                    views[camera] = await provision_view(native, live, [entity], camera_name=NAMES[camera], production=True)
                config = await native('commands/cameraGetConfig', {})
                if not all(snapshot_view_matches(config, view, entity) for view in views.values()):
                    raise RuntimeError('Automatic camera view verification failed')
                manifest = json.loads(SETTINGS.read_text())
                manifest.setdefault('devices', {})[KEY] = {
                    'root': str(directory), 'entities': [entity], 'entries': [entry['entry_id']],
                    'views': views, 'created_views': [], 'created_sources': []}
                save_private(SETTINGS, manifest)
                registry[KEY] = {**access, 'last_url': access['url'], 'dashboard': 'echo-guest-show-7'}
                save_private(STORE / 'kiosk-admin.json', registry)
                # Keep physical density untouched. Only this browser's zoom is
                # adjusted so the Show 8 uses the already-tested tall layout.
                await native('settings', {'browser.zoom': .75, 'voice.enabled': True}, 'PATCH')
                print('Independent owner controls, camera alerts and Show 8 layout configured', flush=True)
                return
            if not access.get('config_entry'):
                flow = await ha('config/config_entries/flow', {'handler': 'esphome', 'show_advanced_options': False})
                flow = await ha('config/config_entries/flow/' + flow['flow_id'],
                                {'host': '192.168.0.108', 'port': 6053})
                if flow.get('step_id') == 'encryption_key':
                    flow = await ha('config/config_entries/flow/' + flow['flow_id'],
                                    {'noise_psk': current['btproxy.key']})
                if flow['type'] != 'create_entry':
                    raise RuntimeError('HA integration needs manual review: ' + str(flow.get('step_id', flow.get('reason'))))
                access['config_entry'] = flow['result']['entry_id']
                save_private(STORE / 'show8-access.json', access)
            devices = await ws({'type': 'config/device_registry/list'})
            device = next((d for d in devices if access['config_entry'] in d['config_entries']), None)
            if device is None:
                raise RuntimeError('HA device registry is not ready yet; retry enrollment shortly')
            areas = await ws({'type': 'config/area_registry/list'})
            area = next(a for a in areas if a['name'].casefold() == 'kitchen')
            await ws({'type': 'config/device_registry/update', 'device_id': device['id'],
                      'name_by_user': NAME, 'area_id': area['area_id']})
            access.update(ha_device=device['id'], area_id=area['area_id'])
            entities = await ws({'type': 'config/entity_registry/list'})
            remote = next((e for e in entities if e.get('device_id') == device['id'] and e['entity_id'].endswith('_remote_admin')), None)
            if remote is None:
                raise RuntimeError('HA native entities are not ready yet; retry enrollment shortly')
            access['admin_sensor'] = remote['entity_id']
            screens = [e['entity_id'] for e in entities if e.get('device_id') == device['id']
                       and e['entity_id'].startswith('light.') and e.get('original_name') == 'Screen']
            if screens:
                await ws({'type': 'homeassistant/expose_entity', 'assistants': ['conversation'],
                          'entity_ids': screens, 'should_expose': False})
                if len(screens) != 1:
                    raise RuntimeError('Expected exactly one native screen light')
                stable_screen = 'light.' + KEY + '_screen'
                if screens[0] != stable_screen:
                    await ws({'type': 'config/entity_registry/update',
                              'entity_id': screens[0], 'new_entity_id': stable_screen})
                access['screen_entity'] = stable_screen
            from music_assistant_client import MusicAssistantClient
            # Reuse the explicitly approved MA integration credential for
            # administration, not the kiosk's restricted playback credential.
            entries = json.loads(Path('/config/.storage/core.config_entries').read_text())['data']['entries']
            ma_config = next(e['data'] for e in entries if e['domain'] == 'music_assistant')
            async with MusicAssistantClient(ma_config['url'], None, token=ma_config['token']) as ma:
                receiver = current['sendspin.client_id']
                player = await ma.send_command('config/players/get', player_id=receiver)
                if not player:
                    raise RuntimeError('Local music receiver has not connected yet')
                parent = await ma.send_command('config/players/get_value', player_id=receiver, key='protocol_parent_id')
                player_id = parent or receiver
                for pid in dict.fromkeys((player_id, receiver)):
                    await ma.send_command('config/players/save', player_id=pid, values={'name': NAME})
                entities = await ws({'type': 'config/entity_registry/list'})
                player_entity = next(e for e in entities if e['platform'] == 'music_assistant' and e['unique_id'] == player_id)
                update = {'type': 'config/entity_registry/update', 'entity_id': player_entity['entity_id'], 'name': NAME}
                if player_entity['entity_id'] != 'media_player.' + KEY:
                    update['new_entity_id'] = 'media_player.' + KEY
                await ws(update)
                if player_entity.get('device_id'):
                    await ws({'type': 'config/device_registry/update', 'device_id': player_entity['device_id'],
                              'name_by_user': NAME, 'area_id': area['area_id']})
                access.update(player_id=player_id, receiver_id=receiver, player_entity='media_player.' + KEY)
            save_private(STORE / 'show8-access.json', access)
            print('HA device, kitchen area and independent local music player enrolled', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['configure', 'pair', 'status', 'integrate', 'finish', 'inspect', 'voice-reload'])
    try:
        asyncio.run(main(parser.parse_args().action))
    except Exception as error:
        # Upstream errors can contain credential URLs or response bodies.
        print('Show 8 setup stopped safely:', type(error).__name__,
              str(error) if isinstance(error, RuntimeError) else '', flush=True)
        raise SystemExit(1) from None
