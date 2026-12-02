"""Actual Frigate detections from an isolated recording replay, Bedroom only.

Temporary process-local routing selects the test server/topic. Production
manifest, camera streams, MQTT review topics and Frigate configuration remain
unchanged. All temporary native camera items are removed in finally.
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys

import aiohttp

sys.path.insert(0, '/config/packages')
import echo_camera_auto_view as controller
import echo_camera_snapshots as snapshots

TEST_API = 'http://192.168.0.10:15000'
PREFIX = 'frigate/echo_snapshot_trial'


async def main(device='echo_show_1'):
    auth = json.loads(Path('/config/.storage/auth').read_text())['data']
    owner = next(u['id'] for u in auth['users'] if u.get('is_owner'))
    refresh = next(t for t in auth['refresh_tokens'] if t['user_id'] == owner
                   and t.get('token_type') == 'normal')
    admin = json.loads(controller.REGISTRY.read_text())[device]
    original_devices = controller.DEVICES
    original_cooldown = controller.COOLDOWN
    original_collect = snapshots.collect
    original_config = snapshots.trial_config
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
        async with session.post('http://127.0.0.1:8123/auth/token', data={
                'grant_type': 'refresh_token', 'refresh_token': refresh['token'],
                'client_id': refresh['client_id']}) as response:
            response.raise_for_status()
            token = (await response.json())['access_token']
        headers = {'Authorization': 'Bearer ' + token}
        async with session.get('http://127.0.0.1:8123/api/states/' + admin['admin_sensor'],
                               headers=headers) as response:
            base = (await response.json())['state'].rstrip('/')
        kh = {'Authorization': 'Bearer ' + admin['token']}

        async def api(path, data=None):
            async with session.request('GET' if data is None else 'POST',
                    base + '/api/' + path, headers=kh, json=data) as response:
                response.raise_for_status()
                result = await response.json()
                if result.get('ok') is False:
                    raise RuntimeError('Kiosk rejected ' + path)
                return result.get('data', result)

        if (await api('fleet/identity'))['id'] != admin['kiosk_id']:
            raise RuntimeError('Identity mismatch')
        config = await api('commands/cameraGetConfig', {})
        trial = original_config(device, 'snug')
        if not trial:
            raise RuntimeError('Snapshot trial is disabled')
        directory = Path(trial.get('root', snapshots.ROOT))
        original_view = next(v for v in config['views'] if v['id'] == trial['view'])
        created_view = server = task = None
        try:
            server = await api('commands/cameraPutServer', {
                'name': 'Snapshot trial actual detector', 'baseUrl': 'http://192.168.0.10:11984'})
            source = await api('commands/cameraPutSource', {
                'name': 'Recorded detection test', 'kind': 'go2rtc',
                'serverId': server['id'], 'streamName': 'replay'})
            created_view = await api('commands/cameraPutView', {
                'name': 'Snapshot trial · Frigate replay', 'grid': 2,
                'cameraIds': [source['id']] + original_view['cameraIds'][1:],
                'showCameraNames': True})

            class Socket:
                def __init__(self, ws): self.ws = ws
                async def receive_json(self): return await self.ws.receive_json()
                async def send_json(self, data):
                    if data.get('topic') == 'frigate/events':
                        data = data | {'topic': PREFIX + '/events'}
                    return await self.ws.send_json(data)

            class SocketContext:
                def __init__(self, cm): self.cm = cm
                async def __aenter__(self): return Socket(await self.cm.__aenter__())
                async def __aexit__(self, *args): return await self.cm.__aexit__(*args)

            class TestSession:
                def __init__(self, real): self.real = real
                def ws_connect(self, *args, **kwargs):
                    return SocketContext(self.real.ws_connect(*args, **kwargs))
                def get(self, url, **kwargs):
                    prefix = 'http://127.0.0.1:8123/api/frigate/snapshot/'
                    if url.startswith(prefix):
                        url = TEST_API + '/api/events/' + url[len(prefix):] + '/snapshot.jpg'
                        kwargs.pop('headers', None)
                    return self.real.get(url, **kwargs)

            async def collect(real, ha_headers, objects, camera, root=None, review=None):
                await original_collect(TestSession(real), ha_headers, objects, camera, root=root)

            def trial_config(device, camera):
                value = original_config(device, camera)
                return value | {'view': created_view['id']} if value else None

            async with session.ws_connect('http://127.0.0.1:8123/api/websocket') as ws:
                await ws.receive_json()
                await ws.send_json({'type': 'auth', 'access_token': token})
                if (await ws.receive_json())['type'] != 'auth_ok':
                    raise RuntimeError('HA authentication rejected')
                await ws.send_json({'id': 1, 'type': 'mqtt/subscribe', 'topic': PREFIX + '/reviews'})
                if not (await ws.receive_json()).get('success'):
                    raise RuntimeError('Subscription rejected')
                print('Waiting for an actual person detection in the replay (up to 60 seconds)', flush=True)
                async with asyncio.timeout(60):
                    while True:
                        message = await ws.receive_json()
                        if message.get('type') != 'event':
                            continue
                        review = json.loads(message['event']['payload'])
                        after = review.get('after', {})
                        data = after.get('data', {})
                        if (review.get('type') in ('new', 'update')
                                and 'person' in data.get('objects', [])
                                and data.get('detections')):
                            break
                print(json.dumps({'actual_review': after['id'], 'objects': data['objects'],
                                  'tracked_objects': data['detections']}), flush=True)
                controller.DEVICES = (device,)
                # An explicit manual test must not be skipped just because a
                # previous test ran recently. Production cooldown is unchanged.
                controller.COOLDOWN = 0
                snapshots.collect = collect
                snapshots.trial_config = trial_config
                task = asyncio.create_task(controller.main(argparse.Namespace(
                    recover=False, camera='snug', event=after['id'],
                    objects=','.join(data['detections']))))
                for _ in range(32):
                    await asyncio.sleep(.25)
                    if task.done():
                        await task
                        raise RuntimeError('Controller declined the preview')
                    lease_path = controller.STORE / (device + '.json')
                    lease = json.loads(lease_path.read_text()) if lease_path.exists() else {}
                    if (lease.get('active') and lease.get('history', {}).get('snug', {}).get('event')
                            == after['id']):
                        break
                else:
                    raise RuntimeError('Controller did not open the trial')
                if '--notify' in sys.argv:
                    await asyncio.sleep(1)
                    async with session.get('http://127.0.0.1:8123/api/states/input_boolean.echo_camera_alert_sound',
                                           headers=headers) as response:
                        sound = (await response.json())['state'] == 'on'
                    async with session.post('http://127.0.0.1:8123/api/services/esphome/ks_' + device + '_notification',
                            headers=headers, json={'title': 'Snug', 'message': 'Person detected',
                            'duration': 3, 'type': 'warning', 'chime': sound, 'scale': 1,
                            'icon': 'mdi:cctv', 'chime_file': '', 'volume': 0, 'image': ''}) as response:
                        response.raise_for_status()
                    print('Normal Snug notification sent; configured sound setting preserved', flush=True)
                    await asyncio.sleep(1)
                    async with session.get(base + '/api/screenshot', headers=kh) as response:
                        response.raise_for_status()
                        (directory / 'notification-replay-preview.jpg').write_bytes(await response.read())
                    await asyncio.sleep(9)
                else:
                    await asyncio.sleep(12)
                async with session.get(base + '/api/screenshot', headers=kh) as response:
                    response.raise_for_status()
                    (directory / 'detector-replay-preview.jpg').write_bytes(await response.read())
                await task
                print(device, 'actual snapshot report:', (directory / 'last-session.json').read_text())
        finally:
            if task is not None and not task.done():
                await asyncio.shield(task)
            controller.DEVICES = original_devices
            controller.COOLDOWN = original_cooldown
            snapshots.collect = original_collect
            snapshots.trial_config = original_config
            if created_view:
                await api('commands/cameraDeleteView', {'id': created_view['id']})
            if server:
                await api('commands/cameraDeleteServer', {'id': server['id']})
            print('Temporary native replay items removed', flush=True)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--device', choices=controller.DEVICES, default='echo_show_1')
parser.add_argument('--notify', action='store_true')
asyncio.run(main(parser.parse_args().device))
