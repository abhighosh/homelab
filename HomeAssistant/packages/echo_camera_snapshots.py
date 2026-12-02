"""Bounded, event-only JPEG snapshots for native automatic camera views.

Local File cameras serve these private JPEGs through HA's authenticated MJPEG
proxy. No public www files, background daemon, video encoder or idle polling.
"""
import asyncio
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile

ROOT = Path('/config/echo-guest/auto-camera/snapshots')
SETTINGS = ROOT / 'trial.json'
SLOTS = 1
RETRY_DELAYS = (0, .5, 1, 2)
VALID_ID = re.compile(r'^[A-Za-z0-9_.-]+$')


def snapshot_view_matches(config, view_id, entity):
    view = next((v for v in config.get('views', []) if v['id'] == view_id), {})
    ids = view.get('cameraIds') or []
    source = next((c for c in config.get('cameras', []) if len(ids) == 2 and c['id'] == ids[1]), {})
    return view.get('grid') == 2 and source.get('entityId') == entity


def trial_config(device, camera):
    try:
        data = json.loads(SETTINGS.read_text())
        if data.get('version') == 2:
            config = data.get('devices', {}).get(device, {})
            view = config.get('views', {}).get(camera)
            if data.get('enabled') is True and view and len(config.get('entities', [])) == SLOTS:
                return config | {'view': view}
            return None
        # Legacy single-camera trial remains readable during migration.
        if device != 'echo_show_1' or camera != 'snug':
            return None
        if data.get('enabled') is True and len(data.get('entities', [])) == SLOTS:
            return data
    except (OSError, ValueError):
        pass
    return None


def write_jpeg(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.jpeg-')
    with os.fdopen(fd, 'wb') as out:
        out.write(content)
    os.replace(tmp, path)


def placeholder():
    from PIL import Image
    out = io.BytesIO()
    Image.new('RGB', (640, 360), '#111111').save(out, 'JPEG')
    return out.getvalue()


def reset(root=None):
    root = Path(root) if root is not None else ROOT
    empty = placeholder()
    for index in range(SLOTS):
        write_jpeg(root / f'{index + 1}.jpg', empty)


class SnapshotStrip:
    """Show the latest distinct best frame, never another event's history."""
    def __init__(self, root=None):
        self.root = Path(root) if root is not None else ROOT
        self.hashes = set()
        self.count = 0
        self.frames = []

    def add(self, content):
        from PIL import Image
        digest = hashlib.sha256(content).hexdigest()
        if digest in self.hashes:
            return False
        # Decode and bound dimensions before accepting untrusted image bytes.
        with Image.open(io.BytesIO(content)) as source:
            source.load()
            image = source.convert('RGB')
        # Preserve the complete image and its proportions; let Kiosk contain
        # it in the equal-width pane without cutting off people or context.
        image.thumbnail((960, 720))
        out = io.BytesIO()
        image.save(out, 'JPEG', quality=85)
        content = out.getvalue()
        # HA suppresses identical MJPEG frames; Android Chromium displays the
        # previous multipart frame. Alternate an invisible JPEG comment so a
        # newly populated slot does not stay on its blank predecessor forever.
        versions = tuple(content[:2] + b'\xff\xfe\x00\x03' + marker + content[2:]
                         for marker in (b'A', b'B'))
        write_jpeg(self.root / '1.jpg', versions[0])
        self.frames[:] = [versions]
        self.hashes = {digest}
        self.count = 1
        return True

    async def pulse(self):
        phase = 0
        while True:
            await asyncio.sleep(1)
            phase = 1 - phase
            for index, versions in enumerate(list(self.frames), 1):
                await asyncio.to_thread(write_jpeg, self.root / f'{index}.jpg', versions[phase])


async def provision_view(api, live_view, entities, camera_name='Snug', production=False):
    config = await api('commands/cameraGetConfig', {})
    live = next(v for v in config['views'] if v['id'] == live_view)
    ids = [live['cameraIds'][0]]
    live_source = next(c for c in config['cameras'] if c['id'] == ids[0])
    if live_source.get('name') != camera_name + ' · Live':
        await api('commands/cameraPutSource', {'id': ids[0], 'name': camera_name + ' · Live'})
    for index, entity in enumerate(entities, 1):
        name = camera_name + ' · Detection snapshot'
        source = next((c for c in config['cameras'] if c.get('entityId') == entity
                       and c.get('name') == name
                       and c.get('preferredProtocol') == 'mjpeg'), None)
        if source is None:
            source = await api('commands/cameraPutSource', {
                'name': name, 'kind': 'ha', 'entityId': entity,
                'preferredProtocol': 'mjpeg'})
        elif source.get('name') != name:
            await api('commands/cameraPutSource', {'id': source['id'], 'name': name})
        ids.append(source['id'])
    name = camera_name + (' · Automatic (live + snapshot)' if production else ' · Snapshot trial')
    view = next((v for v in config['views'] if v['name'] == name
                 and v['cameraIds'] == ids and v.get('grid') == 2
                 and v.get('showCameraNames') is True), None)
    existing = next((v for v in config['views'] if v['name'] == name), None)
    if view is None:
        view = await api('commands/cameraPutView', {
            **({'id': existing['id']} if existing else {}),
            'name': name, 'cameraIds': ids, 'grid': 2, 'showCameraNames': True})
    return view['id']


async def collect(session, headers, objects, camera='snug', root=None, review=None):
    """Only fetch snapshots on best-frame changes; lifetime owned by caller.

    The review's detection IDs constrain delivery, even if two people appear at
    once. HA's existing Frigate proxy handles upstream authentication privately.
    """
    strip = SnapshotStrip(root)
    pulse = asyncio.create_task(strip.pulse())
    try:
        await _collect(session, headers, objects, camera, strip, review=review)
        # Keep populated stills flowing until the owning view is dismissed.
        await asyncio.Future()
    finally:
        pulse.cancel()
        await asyncio.gather(pulse, return_exceptions=True)
        write_jpeg(strip.root / 'last-session.json', json.dumps({
            'camera': camera, 'images': strip.count}).encode())


async def _collect(session, headers, objects, camera, strip, review=None):
    ids = {value for value in objects if VALID_ID.fullmatch(value)}
    if not ids:
        return
    seen = {}
    ready = set()

    async def image(path, params=None):
        try:
            async with asyncio.timeout(2):
                return await read_image(path, params)
        except Exception:
            # Snapshots must never prevent, interrupt or close live playback.
            return False

    async def read_image(path, params):
        async with session.get('http://127.0.0.1:8123/api/frigate/' + path,
                               params=params, headers=headers) as response:
            if response.status == 200:
                content = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    content.extend(chunk)
                    if len(content) > 4 * 1024 * 1024:
                        return False
                await asyncio.to_thread(strip.add, bytes(content))
                return True
        return False

    async def fetch(object_id):
        ok = await image('snapshot/' + object_id,
                         {'crop': '0', 'height': '720', 'bbox': '1', 'timestamp': '0'})
        if ok:
            ready.add(object_id)
        return ok

    async def retry():
        # Only retry during this popup, not at rest. A review can arrive before
        # its snapshot is ready, or after a very short track has already ended.
        for delay in RETRY_DELAYS:
            await asyncio.sleep(delay)
            for object_id in sorted(ids - ready):
                await fetch(object_id)
            if ready == ids:
                return
            if strip.count == 0 and review and VALID_ID.fullmatch(review):
                await image(f'notifications/{review}/{camera}/review_thumbnail.webp')

    async def updates():
        async with session.ws_connect('http://127.0.0.1:8123/api/websocket') as ws:
            await ws.receive_json()
            await ws.send_json({'type': 'auth', 'access_token': headers['Authorization'][7:]})
            if (await ws.receive_json()).get('type') != 'auth_ok':
                return
            await ws.send_json({'id': 1, 'type': 'mqtt/subscribe', 'topic': 'frigate/events'})
            ack = await ws.receive_json()
            if not ack.get('success'):
                return
            while True:
                msg = await ws.receive_json()
                if msg.get('type') != 'event':
                    continue
                try:
                    event = json.loads(msg['event']['payload'])
                    after = event['after']
                    object_id = after.get('id')
                    if (object_id not in ids or after.get('camera') != camera
                            or after.get('label') != 'person'):
                        continue
                    frame = (after.get('snapshot') or {}).get('frame_time')
                    if frame is not None and seen.get(object_id) != frame:
                        seen[object_id] = frame
                        await fetch(object_id)
                except (KeyError, TypeError, ValueError):
                    continue

    task = asyncio.create_task(retry())
    try:
        try:
            await updates()
        except Exception:
            # MQTT failure must not cancel the independent initial/retry fetches.
            pass
        await task
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
