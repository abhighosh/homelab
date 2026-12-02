"""On-demand trusted-guest transitions through native HA and Kiosk APIs.

No background polling; stable Kiosk identity is checked at the HA-discovered URL.
Private enrollment data and owner snapshots live outside source control.
"""
import argparse
import asyncio
import fcntl
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

STORE = Path('/config/echo-guest')


def guest_settings(owner, token, dashboard):
    """Settings owned by the transition; no HA token or receiver identity changes."""
    return {
        'browser.start_url': owner['ha.url'].rstrip('/') + '/' + dashboard + '/home',
        'sendspin.ma_token': token,
        'sendspin.player_source': '', 'sendspin.player': '',
        'sendspin.player_name': '', 'sendspin.speaker_pill': False,
        'ha.kiosk_mode': True, 'ha.kiosk_hide_sidebar': True,
        'ha.kiosk_hide_header': False, 'ha.rotation_enabled': False,
        'ha.return_home_enabled': False, 'screensaver.dashboard_view': '',
        'voice.enabled': False, 'kiosk.enabled': True,
        'kiosk.disable_status_bar': True, 'kiosk.disable_context_menus': True,
        'kiosk.disable_pull_to_refresh': True, 'kiosk.disable_gestures': True,
        'kiosk.allow_drawer': True, 'kiosk.allow_dashboard': True,
        'kiosk.allow_intercom': True, 'kiosk.allow_music': True,
        'kiosk.allow_music_library': False,
        'kiosk.allow_sendspin_player': True, 'kiosk.allow_screensaver': True,
        'kiosk.allow_camera': False, 'kiosk.allow_apps': False,
        'kiosk.allow_ha_kiosk': False, 'kiosk.allow_alarms': False,
        'kiosk.allow_hold': False, 'kiosk.allow_lockdown': False,
        'kiosk.allow_theme': False,
    }


def validate_fleet(definitions, keys):
    profiles = json.loads(definitions['fleet.profiles']['value'] or '[]')
    for p in profiles:
        if not set(keys).issubset(set(p.get('excluded', []))):
            raise ValueError('Guest transition settings are still shared by a fleet profile')
        if 'sendspin.ma_token' in p.get('credentials', []) or p.get('dashboard'):
            raise ValueError('Fleet still shares music credentials or dashboard navigation')


def save_private(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    temp = path.with_suffix('.tmp')
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


async def stop_echo_playback(ha, entity, set_status, sleep=asyncio.sleep,
                             native_status=None):
    """Stop only the enrolled Echo and confirm it is safe to change credentials."""
    idle = {'idle', 'off', 'standby'}
    player = await ha('/api/states/' + entity)
    if player['state'] in idle:
        return
    if player['state'] in ('unknown', 'unavailable'):
        # Following another speaker intentionally stops this kiosk's own
        # Sendspin receiver. HA then reports the local player unavailable.
        # Only the identity-verified native API can prove that case safe.
        # `playing` refers to the followed speaker, not local audio here;
        # never send a transport action to that other speaker.
        if native_status is not None:
            native = await native_status()
            if (isinstance(native, dict)
                    and isinstance(native.get('remotePlayer'), str)
                    and native['remotePlayer'].strip()
                    and native.get('running') is False
                    and native.get('connected') is False):
                return
        raise ValueError('Echo playback is unavailable; mode was not changed')
    await set_status('Stopping playback…')
    await ha('/api/services/media_player/media_stop', {'entity_id': entity})
    for _ in range(15):
        await sleep(1)
        if (await ha('/api/states/' + entity))['state'] in idle:
            return
    raise ValueError('Echo did not stop playback; mode was not changed')


async def transition(device, mode):
    import aiohttp

    admin = json.loads((STORE / 'kiosk-admin.json').read_text())[device]
    account = json.loads((STORE / 'accounts.json').read_text())[device]
    snapshot_path = STORE / (device + '-owner.json')
    auth = json.loads(Path('/config/.storage/auth').read_text())['data']
    owner_id = next(u['id'] for u in auth['users'] if u.get('is_owner'))
    refresh = next(t for t in auth['refresh_tokens'] if t['user_id'] == owner_id
                   and t.get('token_type') == 'normal')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as s:
        async with s.post('http://127.0.0.1:8123/auth/token', data={
            'grant_type': 'refresh_token', 'refresh_token': refresh['token'],
            'client_id': refresh['client_id']}) as r:
            r.raise_for_status()
            ha_headers = {'Authorization': 'Bearer ' + (await r.json())['access_token']}

        async def ha(path, data=None):
            async with s.request('GET' if data is None else 'POST',
                                 'http://127.0.0.1:8123' + path,
                                 headers=ha_headers, json=data) as r:
                r.raise_for_status()
                return await r.json()

        state = await ha('/api/states/' + admin['admin_sensor'])
        base = state['state'].rstrip('/')
        if base in ('unavailable', 'unknown'):
            # ESPHome may still be reconnecting just after a native app restart.
            # A cached address is only accepted after the stable ID check below.
            base = admin.get('last_url', '')
        parsed = urlsplit(base)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname:
            raise ValueError('Kiosk administration address is unavailable')
        kiosk_headers = {'Authorization': 'Bearer ' + admin['token']}

        async def kiosk(path, data=None, method=None):
            async with s.request(method or ('GET' if data is None else 'POST'),
                                 base + '/api/' + path, headers=kiosk_headers,
                                 json=data) as r:
                r.raise_for_status()
                result = await r.json()
                if isinstance(result, dict) and result.get('ok') is False:
                    raise RuntimeError('Kiosk command failed: ' + path)
                return result

        async def command(name, data=None):
            return await kiosk('commands/' + name, data or {})

        identity = await kiosk('fleet/identity')
        if identity['id'] != admin['kiosk_id']:
            raise ValueError('Discovered Kiosk identity does not match enrollment')
        if admin.get('last_url') != base:
            registry = json.loads((STORE / 'kiosk-admin.json').read_text())
            registry[device]['last_url'] = base
            save_private(STORE / 'kiosk-admin.json', registry)
        definitions = {x['key']: x for x in (await kiosk('settings'))['settings']}
        # The owner has chosen PIN-free kiosk exit on this trusted household
        # fleet. Guest mode is a convenience UI, not a physical security boundary.
        # Plain settings export omits secrets; full backup includes the owner
        # music token. Persist only the narrow transition-owned subset below.
        current = (await kiosk('config/export'))['settings']
        patch = guest_settings(current, account['token'], admin['dashboard'])
        validate_fleet(definitions, set(patch) | {'lockdown.enabled'})
        helper = 'input_boolean.' + device + '_guest_mode'
        status = 'input_text.' + device + '_guest_status'
        previous_guest = (await ha('/api/states/' + helper))['state'] == 'on'
        if mode == 'guest' and not previous_guest:
            save_private(snapshot_path, {k: current[k] for k in patch} |
                         {'lockdown.enabled': current.get('lockdown.enabled', False),
                          'sendspin.ma_url': current['sendspin.ma_url']})
        if not snapshot_path.exists():
            raise ValueError('Owner recovery snapshot is missing')
        owner_settings = json.loads(snapshot_path.read_text())
        target = patch if mode == 'guest' else owner_settings
        rollback = {k: current[k] for k in patch} | {
            'lockdown.enabled': current.get('lockdown.enabled', False),
            'sendspin.ma_url': current['sendspin.ma_url']}

        async def set_guest(enabled):
            await ha('/api/services/input_boolean/turn_' + ('on' if enabled else 'off'),
                     {'entity_id': helper})

        async def set_status(value):
            await ha('/api/services/input_text/set_value',
                     {'entity_id': status, 'value': value})

        if previous_guest == (mode == 'guest') and all(
                current.get(k) == v for k, v in target.items()):
            await set_status('Guest mode' if mode == 'guest' else 'Owner mode')
            return {'ok': True, 'mode': mode}
        async def native_playback_status():
            result = await command('sendspinStatus')
            data = result.get('data')
            return json.loads(data) if isinstance(data, str) else data

        await stop_echo_playback(ha, admin['player_entity'], set_status,
                                 native_status=native_playback_status)

        async def apply(values):
            # Block interaction while the main WebView visits the MA origin.
            await kiosk('settings', {'lockdown.enabled': True}, 'PATCH')
            await command('hideOverlayPage')
            await command('hideMusicLibrary')
            await command('hideCameraView')
            await command('dismissNotification')
            await kiosk('settings', {k: v for k, v in values.items()
                                    if k != 'lockdown.enabled'}, 'PATCH')
            await command('loadUrl', {'url': owner_settings['sendspin.ma_url']})
            ma = urlsplit(owner_settings['sendspin.ma_url'])
            origin = ma.scheme + '://' + ma.netloc
            # Do not write into HA's origin if the slower MA page has not loaded.
            for _ in range(12):
                await asyncio.sleep(1)
                loaded = await command('evalJs', {'code': 'location.origin'})
                if loaded.get('data') == origin:
                    break
            else:
                raise RuntimeError('Music Assistant browser origin did not load')
            stored = await command('evalJs', {'code': (
                '(() => { if (location.origin !== ' + json.dumps(origin) + ') return false; '
                'localStorage.setItem("ma_access_token", ' + json.dumps(values['sendspin.ma_token']) + '); '
                'localStorage.setItem("ks_ma_seed", ' + json.dumps(values['sendspin.ma_token']) + '); '
                'return localStorage.getItem("ma_access_token") === ' + json.dumps(values['sendspin.ma_token']) + '; })()')})
            if stored.get('data') not in (True, 'true'):
                raise RuntimeError('Music Assistant browser session replacement failed')
            try:
                await command('restartApp')
            except (aiohttp.ClientConnectionError, asyncio.TimeoutError):
                # Restart intentionally tears down the HTTP server mid-response.
                pass
            for _ in range(15):
                await asyncio.sleep(1)
                try:
                    confirmed = {x['key']: x for x in (await kiosk('settings'))['settings']}
                    if confirmed['browser.start_url'].get('value') == values['browser.start_url']:
                        break
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    continue
            else:
                raise RuntimeError('Kiosk did not return after restart')
            await kiosk('settings', {'lockdown.enabled': values.get('lockdown.enabled', False)}, 'PATCH')
            await command('loadStartUrl')

        await set_status('Switching to ' + mode + '…')
        await set_guest(True)  # Suppress alerts throughout both transitions.
        try:
            if mode == 'guest' and not previous_guest:
                # A stopped owner Spotify queue must not become a guest's Play
                # action. Clear only this idle receiver; library/history remain.
                from music_assistant_client import MusicAssistantClient
                entries = json.loads(Path('/config/.storage/core.config_entries').read_text())['data']['entries']
                config = next(e['data'] for e in entries if e['domain'] == 'music_assistant')
                async with MusicAssistantClient(config['url'], None, token=account['token']) as ma:
                    await ma.send_command('player_queues/clear', queue_id=account['player_id'])
            await apply(target)
            await set_guest(mode == 'guest')
            await set_status('Guest mode' if mode == 'guest' else 'Owner mode')
        except Exception:
            try:
                await apply(rollback)
                await set_guest(previous_guest)
                await set_status('Switch failed; previous mode restored')
            except Exception:
                await set_status('Recovery needed; camera alerts remain suppressed')
            raise
    return {'ok': True, 'mode': mode}


def main():
    p = argparse.ArgumentParser()
    def device_key(value):
        if not re.fullmatch(r'echo_show_[1-9][0-9]*', value):
            raise argparse.ArgumentTypeError('Expected an enrolled echo_show_N device')
        return value
    p.add_argument('device', type=device_key)
    p.add_argument('mode', choices=['guest', 'owner'])
    args = p.parse_args()
    STORE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STORE / (args.device + '.lock')).open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = asyncio.run(transition(args.device, args.mode))
        except BlockingIOError:
            result = {'ok': False, 'error': 'A mode transition is already running'}
        except ValueError as e:
            result = {'ok': False, 'error': str(e)}
        except RuntimeError as e:
            result = {'ok': False, 'error': str(e)}
        except Exception as e:
            # API errors/URLs must never leak tokens or private browser storage.
            result = {'ok': False, 'error': 'Transition failed (' + type(e).__name__ + ')'}
        print(json.dumps(result))


if __name__ == '__main__':
    main()
