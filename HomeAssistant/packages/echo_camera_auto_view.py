"""Person-triggered native Kiosk views; event-driven, no extra video processing."""
import argparse
import asyncio
import fcntl
import json
import os
from pathlib import Path
import re
import time

STORE = Path('/config/echo-guest/auto-camera')
REGISTRY = Path('/config/echo-guest/kiosk-admin.json')
CAMERAS = {
    'garage': '789f94d646aaf3e43dc0907ee0004703',
    'living_room_side': 'e3f4a6a59c3f99b32d5bcbae7c58b1f8',
    'kitchen': 'eb4d03fe10b2d6c91922d34fc14e5a45',
    'living_room_back': '54bcc35f2414891ba5162210cd9d85eb',
    'snug': '68b76d2be9ab8ad1225e0412742a0e8c',
    'nest': '4323378f53def02f6d8fe112b7226033',
}
# Tests/replays may restrict this; production discovers enrolled devices.
DEVICES = None
COOLDOWN = 120
DURATION = 15


def enrolled_devices(registry):
    return tuple(sorted(k for k in registry if re.fullmatch(r'echo_show_[1-9][0-9]*', k)))


def owner_mode(state):
    # Missing or unavailable guest helpers must never expose camera alerts.
    return state == 'off'


def safe_to_open(state, screen_state=None):
    # Missing fields fail closed. Don't replace another native full-screen view.
    # Hardware-button sleep is exposed as screen off, not screensaver active.
    return (screen_state == 'on'
            and state.get('intercomShown') is False
            and state.get('nowPlayingShown') is False
            and isinstance(state.get('cameraView'), dict)
            and state['cameraView'].get('active') is False)


def owns_view(state, view):
    camera = state.get('cameraView') or {}
    return (state.get('intercomShown') is False and camera.get('active') is True
            and camera.get('viewId') == view)


def cooldown_allows(saved, camera, event, now):
    previous = saved.get(camera, {})
    return previous.get('event') != event and now - previous.get('time', 0) >= COOLDOWN


async def silent_view(api, camera):
    """Provision a native video-only view without changing audio preferences."""
    config = await api('commands/cameraGetConfig', {})
    original = next(v for v in config['views'] if v['id'] == CAMERAS[camera])
    source = next(c for c in config['cameras'] if c['id'] == original['cameraIds'][0])
    stream = 'echo_silent_' + camera
    name = original['name'] + ' · Automatic (silent)'
    silent = next((c for c in config['cameras'] if c.get('streamName') == stream
                   and c.get('serverId') == source['serverId']), None)
    if silent is None:
        silent = await api('commands/cameraPutSource', {
            'name': name, 'kind': 'go2rtc', 'serverId': source['serverId'],
            'streamName': stream})
    view = next((v for v in config['views'] if v['name'] == name
                 and v['cameraIds'] == [silent['id']]), None)
    if view is None:
        view = await api('commands/cameraPutView', {
            'name': name, 'cameraIds': [silent['id']], 'showCameraNames': False})
    return view['id']


def save(path, value):
    tmp = path.with_suffix('.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(value, f)
    os.replace(tmp, path)


async def main(args):
    import aiohttp
    STORE.mkdir(parents=True, exist_ok=True, mode=0o700)
    registry = json.loads(REGISTRY.read_text())
    devices = DEVICES if DEVICES is not None else enrolled_devices(registry)
    if args.recover and not any(
            path.exists() and json.loads(path.read_text()).get('active')
            for path in (STORE / (key + '.json') for key in devices)):
        print('No interrupted automatic views')
        return
    auth = json.loads(Path('/config/.storage/auth').read_text())['data']
    owner = next(u['id'] for u in auth['users'] if u.get('is_owner'))
    refresh = next(t for t in auth['refresh_tokens'] if t['user_id'] == owner
                   and t.get('token_type') == 'normal')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
        async with session.post('http://127.0.0.1:8123/auth/token', data={
            'grant_type': 'refresh_token', 'refresh_token': refresh['token'],
            'client_id': refresh['client_id']}) as r:
            r.raise_for_status()
            headers = {'Authorization': 'Bearer ' + (await r.json())['access_token']}

        async def ha(entity):
            async with session.get('http://127.0.0.1:8123/api/states/' + entity,
                                   headers=headers) as r:
                r.raise_for_status()
                return (await r.json())['state']

        async def device(key):
            lock = (STORE / (key + '.lock')).open('a')
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                lock.close()
                return {'device': key, 'result': 'already showing an automatic view'}
            lease_path = STORE / (key + '.json')
            ws = None
            snapshot_task = None
            snapshot_trial = False
            snapshot_root = None
            try:
                lease = json.loads(lease_path.read_text()) if lease_path.exists() else {}
                if args.recover and not lease.get('active'):
                    return {'device': key, 'result': 'no recovery needed'}
                if not args.recover:
                    if not owner_mode(await ha('input_boolean.' + key + '_guest_mode')):
                        return {'device': key, 'result': 'guest mode'}
                    if await ha('light.' + key + '_screen') != 'on':
                        return {'device': key, 'result': 'screen asleep or unavailable'}
                    if await ha('input_boolean.echo_' + args.camera + '_auto_view') != 'on':
                        return {'device': key, 'result': 'disabled'}
                    if not cooldown_allows(lease.get('history', {}), args.camera, args.event, time.time()):
                        return {'device': key, 'result': 'cooldown or duplicate event'}
                admin = registry[key]
                base = await ha(admin['admin_sensor'])
                if base in ('unknown', 'unavailable'):
                    raise RuntimeError('Kiosk discovery unavailable')
                base = base.rstrip('/')
                kh = {'Authorization': 'Bearer ' + admin['token']}

                async def api(path, data=None):
                    async with session.request('GET' if data is None else 'POST',
                                               base + '/api/' + path, headers=kh, json=data) as r:
                        r.raise_for_status()
                        result = await r.json()
                        if result.get('ok') is False:
                            raise RuntimeError('Native camera command rejected')
                        return result.get('data', result)

                if (await api('fleet/identity'))['id'] != admin['kiosk_id']:
                    raise RuntimeError('Kiosk identity mismatch')
                ws = await session.ws_connect(base + '/api/ws', params={'token': admin['token']})
                state = None
                async with asyncio.timeout(5):
                    while state is None:
                        msg = await ws.receive_json()
                        if msg.get('type') == 'state':
                            state = msg.get('device', msg)
                if args.recover:
                    snapshot_trial = lease.get('snapshot_trial', False)
                    snapshot_root = lease.get('snapshot_root')
                    if ((state.get('cameraView') or {}).get('viewId') == lease['view']
                            and state.get('intercomShown') is not False):
                        return {'device': key, 'result': 'recovery deferred during intercom'}
                    if owns_view(state, lease['view']):
                        await api('commands/hideCameraView', {})
                    lease['active'] = False
                    save(lease_path, lease)
                    return {'device': key, 'result': 'recovered expired automatic view'}
                if not safe_to_open(state, await ha('light.' + key + '_screen')):
                    return {'device': key, 'result': 'screen asleep or native view open'}
                view = await silent_view(api, args.camera)
                # A missing/disabled manifest or preparation failure retains
                # live-only. Each device owns its own still-image file.
                from echo_camera_snapshots import trial_config, reset, collect, snapshot_view_matches
                trial = trial_config(key, args.camera)
                if trial and trial.get('view') and args.objects:
                    try:
                        native = await api('commands/cameraGetConfig', {})
                        if not snapshot_view_matches(native, trial['view'], trial['entities'][0]):
                            raise RuntimeError('Automatic snapshot view is missing or belongs to another device')
                        snapshot_root = trial.get('root')
                        await asyncio.to_thread(reset, snapshot_root)
                        view = trial['view']
                        snapshot_trial = True
                    except Exception:
                        pass
                # Provisioning can take time: respect a hardware sleep pressed
                # while sources/snapshots were being prepared too.
                if await ha('light.' + key + '_screen') != 'on':
                    return {'device': key, 'result': 'screen put to sleep during preparation'}
                history = lease.get('history', {})
                history[args.camera] = {'time': time.time(), 'event': args.event}
                lease = {'active': True, 'view': view, 'history': history,
                         'snapshot_trial': snapshot_trial, 'snapshot_root': snapshot_root}
                # Save first so a restart/timeout can recover a stranded view.
                save(lease_path, lease)
                await api('commands/stopScreensaver', {})
                try:
                    await api('commands/showCameraView', {'viewId': view})
                except Exception:
                    if not snapshot_trial:
                        raise
                    snapshot_trial = False
                    view = await silent_view(api, args.camera)
                    lease['view'] = view
                    lease['snapshot_trial'] = False
                    save(lease_path, lease)
                    await api('commands/showCameraView', {'viewId': view})
                if snapshot_trial:
                    snapshot_task = asyncio.create_task(collect(
                        session, headers, args.objects.split(','), args.camera,
                        root=snapshot_root, review=args.event))
                started = time.monotonic()
                # Native overlay leaves the dashboard underneath unchanged.
                # Stop early if the user dismisses it or chooses another view.
                while time.monotonic() - started < DURATION:
                    await asyncio.sleep(3)
                    camera = await api('commands/getCameraViewState', {})
                    if camera.get('active') is not True or camera.get('viewId') != view:
                        lease['active'] = False
                        save(lease_path, lease)
                        return {'device': key, 'result': 'user changed or dismissed view'}
                    if (await ha('input_boolean.' + key + '_guest_mode') != 'off'
                            or await ha('input_boolean.echo_' + args.camera + '_auto_view') != 'on'):
                        break
                # Get a fresh native snapshot before dismissal; the opening
                # snapshot is no longer authoritative after the viewing period.
                async with session.ws_connect(base + '/api/ws', params={'token': admin['token']}) as check:
                    async with asyncio.timeout(5):
                        while True:
                            msg = await check.receive_json()
                            if msg.get('type') == 'state':
                                state = msg.get('device', msg)
                                break
                if ((state.get('cameraView') or {}).get('viewId') == view
                        and state.get('intercomShown') is not False):
                    return {'device': key, 'result': 'return deferred during intercom'}
                if owns_view(state, view):
                    await api('commands/hideCameraView', {})
                lease['active'] = False
                save(lease_path, lease)
                return {'device': key, 'result': 'shown and returned to dashboard'}
            except Exception as exc:
                # Never print exception URLs (the native WebSocket uses a token).
                return {'device': key, 'result': 'failed safely', 'error': type(exc).__name__}
            finally:
                if snapshot_task is not None:
                    snapshot_task.cancel()
                    await asyncio.gather(snapshot_task, return_exceptions=True)
                if snapshot_trial:
                    # Private event images aren't retained after the popup.
                    try:
                        from echo_camera_snapshots import reset
                        await asyncio.to_thread(reset, snapshot_root)
                    except Exception:
                        pass
                if ws is not None:
                    await ws.close()
                lock.close()

        print(json.dumps(await asyncio.gather(*(device(k) for k in devices))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--camera', choices=CAMERAS)
    parser.add_argument('--event', default='')
    parser.add_argument('--objects', default='')
    parser.add_argument('--recover', action='store_true')
    args = parser.parse_args()
    if not args.recover and (not args.camera or not args.event):
        parser.error('camera and event are required')
    asyncio.run(main(args))
