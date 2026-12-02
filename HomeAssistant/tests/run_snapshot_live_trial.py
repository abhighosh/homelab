"""One-shot Bedroom test: real live feed/controller/MQTT, recorded JPEGs.

Only this process substitutes snapshot HTTP responses for a unique synthetic
object ID. No fabricated review is published, so no other Echo or notification
automation is triggered. Production snapshot collection is never modified.
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys
import time

import aiohttp

sys.path.insert(0, '/config/packages')
import echo_camera_auto_view as controller
import echo_camera_snapshots as snapshots


async def main():
    admin = json.loads(controller.REGISTRY.read_text())['echo_show_1']
    auth = json.loads(Path('/config/.storage/auth').read_text())['data']
    owner = next(u['id'] for u in auth['users'] if u.get('is_owner'))
    refresh = next(t for t in auth['refresh_tokens'] if t['user_id'] == owner
                   and t.get('token_type') == 'normal')
    object_id = f'{int(time.time())}-snapshot-trial'
    fixture_index = 1
    collector = snapshots.collect
    original_devices = controller.DEVICES

    class SnapshotResponse:
        status = 200
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return False
        @property
        def content(self): return self
        async def iter_chunked(self, limit):
            content = (snapshots.ROOT / 'replay' / f'{fixture_index}.jpg').read_bytes()
            for offset in range(0, len(content), limit):
                yield content[offset:offset + limit]

    class SnapshotSession:
        def __init__(self, session): self.session = session
        def get(self, url, **kwargs):
            if url == f'http://127.0.0.1:8123/api/frigate/snapshot/{object_id}':
                return SnapshotResponse()
            return self.session.get(url, **kwargs)
        def ws_connect(self, *args, **kwargs):
            return self.session.ws_connect(*args, **kwargs)

    async def collect(session, headers, objects, camera, root=None, review=None):
        await collector(SnapshotSession(session), headers, objects, camera, root=root)

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
        async with session.post('http://127.0.0.1:8123/auth/token', data={
                'grant_type': 'refresh_token', 'refresh_token': refresh['token'],
                'client_id': refresh['client_id']}) as response:
            response.raise_for_status()
            headers = {'Authorization': 'Bearer ' + (await response.json())['access_token']}
        async with session.get('http://127.0.0.1:8123/api/states/' + admin['admin_sensor'],
                               headers=headers) as response:
            base = (await response.json())['state'].rstrip('/')
        kh = {'Authorization': 'Bearer ' + admin['token']}
        async with session.get(base + '/api/fleet/identity', headers=kh) as response:
            if (await response.json())['id'] != admin['kiosk_id']:
                raise RuntimeError('Kiosk identity mismatch')
        controller.DEVICES = ('echo_show_1',)
        snapshots.collect = collect
        task = asyncio.create_task(controller.main(argparse.Namespace(
            recover=False, camera='snug', event=object_id, objects=object_id)))
        try:
            # Wait for the production controller to open its own leased view.
            lease_path = controller.STORE / 'echo_show_1.json'
            for _ in range(40):
                await asyncio.sleep(.25)
                if task.done():
                    await task
                    return
                lease = json.loads(lease_path.read_text()) if lease_path.exists() else {}
                if (lease.get('active') and lease.get('history', {}).get('snug', {}).get('event')
                        == object_id):
                    break
            else:
                raise RuntimeError('Controller did not open the trial')
            await asyncio.sleep(2)
            for index in range(2, 6):
                fixture_index = index
                payload = {'type': 'update', 'before': {}, 'after': {
                    'id': object_id, 'camera': 'snug', 'label': 'person',
                    'false_positive': False, 'snapshot': {'frame_time': time.time()}}}
                async with session.post('http://127.0.0.1:8123/api/services/mqtt/publish',
                        headers=headers, json={'topic': 'frigate/events',
                                              'payload': json.dumps(payload), 'retain': False}) as response:
                    response.raise_for_status()
                await asyncio.sleep(2)
            await asyncio.sleep(1)
            async with session.get(base + '/api/screenshot', headers=kh) as response:
                response.raise_for_status()
                (snapshots.ROOT / 'live-trial-preview.jpg').write_bytes(await response.read())
            await task
            directory = Path((snapshots.trial_config('echo_show_1', 'snug') or {}).get('root', snapshots.ROOT))
            print('Snapshot report:', (directory / 'last-session.json').read_text())
            print('Trial finished: live Snug video + recorded detection snapshots; Bedroom only')
        finally:
            if not task.done():
                # Let the real controller perform its usual 15-second cleanup.
                await asyncio.shield(task)
            snapshots.collect = collector
            controller.DEVICES = original_devices


asyncio.run(main())
