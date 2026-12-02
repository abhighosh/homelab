"""Owner-run native fleet enrollment. Private inputs live in /config/echo-guest.

Configure new devices: python /config/packages/echo_fleet_provision.py configure
Discover/bind HA and MA identities: ... integrate
Install local guest accounts/widgets: ... finalize
This never enables guest mode or changes an existing device's identity.
"""
import argparse
import asyncio
import json
from pathlib import Path

from echo_guest_controller import save_private, guest_settings

STORE = Path('/config/echo-guest')
ROOMS = {
    '79': (3, 'Kitchen - Echo Show', 'Kitchen'),
    '80': (4, 'Ground Floor Hall - Echo Show', 'Hall'),
    '81': (5, 'Guest Double Bedroom - Echo Show', 'Guest Double Bedroom'),
    '82': (6, 'Second Floor Green Bedroom - Echo Show', 'Green Bedroom'),
}


def shared_settings(definitions, source, profile):
    excluded = set(profile.get('excluded', []))
    credentials = set(profile.get('credentials', []))
    return {d['key']: source[d['key']] for d in definitions
            if d['key'] in source and not d.get('perDevice')
            and d['key'] not in excluded
            and (d['key'] in credentials if d.get('secret') else
                 d.get('category') in profile['categories'])}


async def main(action):
    import aiohttp
    access = json.loads((STORE / 'new-access.json').read_text())
    registry = json.loads((STORE / 'kiosk-admin.json').read_text())
    auth = json.loads(Path('/config/.storage/auth').read_text())['data']
    owner = next(u['id'] for u in auth['users'] if u.get('is_owner'))
    refresh = next(t for t in auth['refresh_tokens'] if t['user_id'] == owner and t.get('token_type') == 'normal')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as session:
        async with session.post('http://127.0.0.1:8123/auth/token', data={
                'grant_type': 'refresh_token', 'refresh_token': refresh['token'], 'client_id': refresh['client_id']}) as r:
            r.raise_for_status()
            ha_headers = {'Authorization': 'Bearer ' + (await r.json())['access_token']}

        async def ha(path, data=None):
            async with session.request('GET' if data is None else 'POST', 'http://127.0.0.1:8123/api/' + path,
                    headers=ha_headers, json=data) as r:
                r.raise_for_status()
                return await r.json()

        async def ws_command(command):
            async with session.ws_connect('http://127.0.0.1:8123/api/websocket') as ws:
                await ws.receive_json()
                await ws.send_json({'type': 'auth', 'access_token': ha_headers['Authorization'][7:]})
                await ws.receive_json()
                await ws.send_json({'id': 1, **command})
                while True:
                    result = await ws.receive_json()
                    if result.get('id') == 1:
                        if not result.get('success'):
                            raise RuntimeError('HA command failed: ' + command['type'])
                        return result['result']

        def kiosk(base, token):
            async def api(path, data=None, method=None):
                async with session.request(method or ('GET' if data is None else 'POST'), base + '/api/' + path,
                        headers={'Authorization': 'Bearer ' + token}, json=data) as r:
                    r.raise_for_status()
                    result = await r.json()
                    if isinstance(result, dict) and result.get('ok') is False:
                        raise RuntimeError('Kiosk command rejected: ' + path)
                    return result.get('data', result) if isinstance(result, dict) else result
            return api

        leader = registry['echo_show_1']
        lead = kiosk(leader['last_url'], leader['token'])
        lead_id = await lead('fleet/identity')
        assert lead_id['id'] == leader['kiosk_id']
        definitions = (await lead('settings'))['settings']
        source = (await lead('config/export'))['settings']
        profile = next(p for p in json.loads(source['fleet.profiles']) if p['name'] == 'Echo Shows')

        if action == 'configure':
            for ip, (number, name, room) in ROOMS.items():
                key = f'echo_show_{number}'
                base = f'http://192.168.0.{ip}:2324'
                api = kiosk(base, access[ip]['token'])
                current = (await api('config/export'))['settings']
                backup = STORE / (key + '-before-enrollment.json')
                if not backup.exists():
                    save_private(backup, current)
                if current.get('browser.start_url') and current.get('device.name') not in ('', name):
                    raise ValueError('New device has an unexpected existing name')
                if key in registry:
                    print(key, 'already configured; preserving identity', flush=True)
                    continue
                patch = shared_settings(definitions, source, profile)
                patch.update({
                    'device.name': name, 'browser.start_url': source['browser.start_url'],
                    'ha.url': source['ha.url'], 'ha.token': source['ha.token'],
                    'esphome.enabled': True, 'esphome.node_name': f'ks-echo-show-{number}',
                    'remote.enabled': True, 'remote.fleet_discovery': True,
                    'sendspin.enabled': source['sendspin.enabled'],
                    'sendspin.ma_url': source['sendspin.ma_url'], 'sendspin.ma_token': source['sendspin.ma_token'],
                    'sendspin.player_source': '', 'sendspin.player': '', 'sendspin.player_name': '',
                    'voice.enabled': source['voice.enabled'],
                    # Household policy: do not inherit a forgotten exit PIN.
                    'kiosk.pin': '', 'kiosk.enabled': source['kiosk.enabled'],
                    'ha.kiosk_mode': True, 'ha.kiosk_hide_sidebar': True,
                    'ha.kiosk_hide_header': False, 'kiosk.disable_status_bar': True,
                    'screensaver.enabled': source['screensaver.enabled'],
                    'fleet.profiles': source['fleet.profiles'],
                })
                await api('settings', patch, 'PATCH')
                for _ in range(12):
                    await asyncio.sleep(1)
                    ident = await api('fleet/identity')
                    if ident.get('id'):
                        break
                if not ident.get('id'):
                    raise RuntimeError('Native identity did not initialize')
                access[ip].update(kiosk_id=ident['id'], key=key, name=name, room=room)
                save_private(STORE / 'new-access.json', access)
                if ident['version'] != lead_id['version']:
                    raise RuntimeError('Align native versions before pairing')
                await lead('commands/fleetInvite', {'id': ident['id'], 'address': f'192.168.0.{ip}',
                    'port': 2324, 'profile': profile['id']})
                await api('commands/fleetAccept', {})
                await lead('commands/fleetSyncNow', {'id': ident['id']})
                registry[key] = {'token': access[ip]['token'], 'kiosk_id': ident['id'], 'last_url': base,
                    'admin_sensor': '', 'player_entity': 'media_player.' + key,
                    'dashboard': f'echo-guest-show-{number}', 'name': name, 'room': room}
                save_private(STORE / 'kiosk-admin.json', registry)
                print(key, name, 'paired to Echo Shows profile', flush=True)
            return

        areas = await ws_command({'type': 'config/area_registry/list'})
        entries = json.loads(Path('/config/.storage/core.config_entries').read_text())['data']['entries']
        config = next(e['data'] for e in entries if e['domain'] == 'music_assistant')
        from music_assistant_client import MusicAssistantClient
        async with MusicAssistantClient(config['url'], None, token=config['token']) as ma:
            for ip, (number, name, room) in ROOMS.items():
                key = f'echo_show_{number}'
                admin = registry[key]
                api = kiosk(admin['last_url'], admin['token'])
                assert (await api('fleet/identity'))['id'] == admin['kiosk_id']
                if action == 'integrate':
                    settings = (await api('config/export'))['settings']
                    if not admin.get('config_entry'):
                        flow = await ha('config/config_entries/flow', {'handler': 'esphome', 'show_advanced_options': False})
                        flow = await ha('config/config_entries/flow/' + flow['flow_id'], {'host': f'192.168.0.{ip}', 'port': 6053})
                        if flow['type'] == 'form' and flow.get('step_id') == 'encryption_key':
                            flow = await ha('config/config_entries/flow/' + flow['flow_id'], {'noise_psk': settings['btproxy.key']})
                        if flow['type'] == 'form' and flow.get('step_id') == 'user':
                            raise RuntimeError('ESPHome connection failed')
                        if flow['type'] == 'form' and flow.get('step_id') == 'confirm':
                            flow = await ha('config/config_entries/flow/' + flow['flow_id'], {})
                        if flow['type'] == 'create_entry':
                            admin['config_entry'] = flow['result']['entry_id']
                        elif flow['type'] == 'abort' and flow.get('reason') == 'already_configured':
                            current_entries = json.loads(Path('/config/.storage/core.config_entries').read_text())['data']['entries']
                            admin['config_entry'] = next(e['entry_id'] for e in current_entries if e['domain'] == 'esphome' and e['data'].get('host') == f'192.168.0.{ip}')
                        else:
                            raise RuntimeError('ESPHome enrollment requires step: ' + str(flow.get('step_id', flow.get('reason', flow['type']))))
                        save_private(STORE / 'kiosk-admin.json', registry)
                        await asyncio.sleep(3)
                    entities = await ws_command({'type': 'config/entity_registry/list'})
                    devices = await ws_command({'type': 'config/device_registry/list'})
                    device = next(d for d in devices if admin['config_entry'] in d['config_entries'])
                    area = next((a for a in areas if a['name'].casefold() == room.casefold()), None)
                    if area is None:
                        raise RuntimeError('Please map room to existing HA area: ' + room + '; available: ' + ', '.join(a['name'] for a in areas))
                    await ws_command({'type': 'config/device_registry/update', 'device_id': device['id'],
                        'name_by_user': name, 'area_id': area['area_id']})
                    admin['ha_device'] = device['id']
                    admin['area_id'] = area['area_id']
                    screens = [e['entity_id'] for e in entities if e.get('device_id') == device['id']
                               and e['entity_id'].startswith('light.') and e.get('original_name') == 'Screen']
                    if screens:
                        await ws_command({'type': 'homeassistant/expose_entity', 'assistants': ['conversation'],
                            'entity_ids': screens, 'should_expose': False})
                    remote = next(e for e in entities if e.get('device_id') == device['id'] and e['entity_id'].endswith('_remote_admin'))
                    admin['admin_sensor'] = remote['entity_id']
                    receiver = settings['sendspin.client_id']
                    player = await ma.send_command('config/players/get', player_id=receiver)
                    if not player:
                        raise RuntimeError('Sendspin receiver not connected yet')
                    parent = await ma.send_command('config/players/get_value', player_id=receiver, key='protocol_parent_id')
                    player_id = parent or receiver
                    for pid in dict.fromkeys((player_id, receiver)):
                        await ma.send_command('config/players/save', player_id=pid, values={'name': name})
                    # MA's HA entry is identified by stable player ID, not its current display slug.
                    entities = await ws_command({'type': 'config/entity_registry/list'})
                    entity = next(e for e in entities if e['platform'] == 'music_assistant' and e['unique_id'] == player_id)
                    wanted = 'media_player.' + key
                    update = {'type': 'config/entity_registry/update', 'entity_id': entity['entity_id'], 'name': name}
                    if entity['entity_id'] != wanted:
                        update['new_entity_id'] = wanted
                    await ws_command(update)
                    if entity.get('device_id'):
                        await ws_command({'type': 'config/device_registry/update', 'device_id': entity['device_id'],
                            'name_by_user': name, 'area_id': area['area_id']})
                    admin['player_id'] = player_id
                    admin['receiver_id'] = receiver
                    save_private(STORE / 'kiosk-admin.json', registry)
                    print(key, 'HA area, native integration and MA player bound', flush=True)
                elif action == 'finalize':
                    if not access[ip].get('controller_token_renewed'):
                        async with session.post(admin['last_url'] + '/api/login', json={
                                'password': access[ip]['password'], 'ttl_days': 365}) as response:
                            response.raise_for_status()
                            token = (await response.json())['token']
                        access[ip].update(token=token, controller_token_renewed=True)
                        admin['token'] = token
                        save_private(STORE / 'new-access.json', access)
                        save_private(STORE / 'kiosk-admin.json', registry)
                        api = kiosk(admin['last_url'], token)
                    from echo_guest_enrollment import enroll
                    accounts = json.loads((STORE / 'accounts.json').read_text())
                    print(await enroll(ma, key, admin['player_id'], accounts['echo_show_1']['source_ids'], accounts, admin['receiver_id']), flush=True)
                    widgets = json.loads(source['screensaver.widgets'] or '[]')
                    for widget in widgets:
                        if widget.get('config', {}).get('entity') == 'sensor.echo_show_1_screensaver_music':
                            widget['config']['entity'] = f'sensor.{key}_screensaver_music'
                    mode = await ha('states/' + f'input_boolean.{key}_guest_mode')
                    if mode['state'] != 'off':
                        raise RuntimeError('Restore owner mode before finalizing a device')
                    # These settings stay local during fleet sync so guests cannot
                    # change another Show; seed their OWNER values once at enrollment.
                    owner_values = {k: source[k] for k in guest_settings(source, '', admin['dashboard'])}
                    owner_values.update({'sendspin.player_source': '', 'sendspin.player': '',
                        'sendspin.player_name': '', 'screensaver.widgets': json.dumps(widgets),
                        'ui.theme': source['ui.theme'], 'kiosk.exit_gesture': source['kiosk.exit_gesture']})
                    await api('settings', owner_values, 'PATCH')
                    await ha('services/input_text/set_value', {'entity_id': f'input_text.{key}_guest_status', 'value': 'Owner mode'})
                    print(key, 'local music account and screensaver widget ready', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['configure', 'integrate', 'finalize'])
    try:
        asyncio.run(main(parser.parse_args().action))
    except Exception as error:
        # Never expose native request/response bodies or credential URLs.
        print('Fleet provisioning stopped safely:', type(error).__name__, str(error) if isinstance(error, (ValueError, RuntimeError, StopIteration)) else '')
        raise SystemExit(1) from None
