import importlib.util
import asyncio
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

spec = importlib.util.spec_from_file_location('snapshots', Path(__file__).parents[1] /
                                            'packages/echo_camera_snapshots.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SnapshotTests(unittest.TestCase):
    def test_scope_defaults_off(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'trial.json'
            with patch.object(module, 'SETTINGS', path):
                self.assertIsNone(module.trial_config('echo_show_1', 'snug'))
                path.write_text(json.dumps({'enabled': True, 'entities': ['x']}))
                self.assertIsNotNone(module.trial_config('echo_show_1', 'snug'))
                self.assertIsNone(module.trial_config('echo_show_2', 'snug'))
                self.assertIsNone(module.trial_config('echo_show_1', 'nest'))
                path.write_text('{bad')
                self.assertIsNone(module.trial_config('echo_show_1', 'snug'))

    def test_rollout_uses_only_configured_camera_and_device(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'trial.json'
            path.write_text(json.dumps({'version': 2, 'enabled': True, 'devices': {
                'echo_show_1': {'entities': ['camera.a'], 'root': '/private/one',
                                'views': {'snug': 's1', 'nest': 'n1'}},
                'echo_show_2': {'entities': ['camera.b'], 'root': '/private/two',
                                'views': {'snug': 's2'}}}}))
            with patch.object(module, 'SETTINGS', path):
                self.assertEqual(module.trial_config('echo_show_1', 'nest')['view'], 'n1')
                self.assertEqual(module.trial_config('echo_show_2', 'snug')['root'], '/private/two')
                self.assertIsNone(module.trial_config('echo_show_2', 'nest'))
                self.assertIsNone(module.trial_config('unknown', 'snug'))
                data = json.loads(path.read_text())
                data['enabled'] = False
                path.write_text(json.dumps(data))
                self.assertIsNone(module.trial_config('echo_show_1', 'snug'))

    def test_devices_do_not_overwrite_or_clear_each_other(self):
        with tempfile.TemporaryDirectory() as directory:
            one, two = Path(directory) / 'one', Path(directory) / 'two'
            module.reset(one)
            module.reset(two)
            content = io.BytesIO()
            Image.new('RGB', (320, 180), 'red').save(content, 'JPEG')
            module.SnapshotStrip(two).add(content.getvalue())
            saved = (two / '1.jpg').read_bytes()
            module.reset(one)
            self.assertEqual((two / '1.jpg').read_bytes(), saved)

    def test_reset_dedupe_capacity_and_private_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(module, 'ROOT', root):
                module.reset()
                strip = module.SnapshotStrip()
                for index in range(7):
                    out = io.BytesIO()
                    Image.new('RGB', (1280, 720), (index * 30, 40, 50)).save(out, 'JPEG')
                    result = strip.add(out.getvalue())
                    self.assertTrue(result)
                    self.assertFalse(strip.add(out.getvalue()))
                self.assertEqual(strip.count, 1)
                self.assertEqual(len(strip.frames), 1)
                self.assertEqual(len(strip.hashes), 1)
                self.assertEqual(len(list(root.glob('*.jpg'))), 1)
                for path in root.glob('*.jpg'):
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                    with Image.open(path) as image:
                        self.assertEqual(image.size, (960, 540))
                with self.assertRaises(Exception):
                    module.SnapshotStrip().add(b'not jpeg')
                module.reset()
                with Image.open(root / '1.jpg') as image:
                    self.assertEqual(image.size, (640, 360))


class ViewTests(unittest.IsolatedAsyncioTestCase):
    async def test_short_event_retries_and_upgrades_review_fallback_without_mqtt(self):
        out = io.BytesIO()
        Image.new('RGB', (320, 180), 'red').save(out, 'JPEG')
        jpeg = out.getvalue()
        calls = []

        class Response:
            def __init__(self, status): self.status = status
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            @property
            def content(self): return self
            async def iter_chunked(self, size): yield jpeg

        class Session:
            def ws_connect(self, url): raise ConnectionError('MQTT unavailable')
            def get(self, url, **kwargs):
                calls.append(url)
                # Snapshot is not ready initially; review thumbnail is ready.
                return Response(404 if len(calls) == 1 else 200)

        with tempfile.TemporaryDirectory() as directory:
            strip = module.SnapshotStrip(directory)
            with patch.object(module, 'RETRY_DELAYS', (0, 0, 0)):
                await module._collect(Session(), {}, ['tracked'], 'snug', strip, review='review-id')
            self.assertEqual(strip.count, 1)
            self.assertEqual(len(calls), 3)
            self.assertTrue(calls[1].endswith('/notifications/review-id/snug/review_thumbnail.webp'))
            self.assertTrue(calls[2].endswith('/snapshot/tracked'))

    async def test_missing_images_have_bounded_retries(self):
        calls = []
        class Response:
            status = 404
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
        class Session:
            def ws_connect(self, url): raise ConnectionError()
            def get(self, url, **kwargs): calls.append(url); return Response()
        with tempfile.TemporaryDirectory() as directory:
            strip = module.SnapshotStrip(directory)
            with patch.object(module, 'RETRY_DELAYS', (0, 0, 0, 0)):
                await module._collect(Session(), {}, ['tracked'], 'snug', strip, review='review-id')
            self.assertEqual(len(calls), 8)
            self.assertEqual(strip.count, 0)

    async def test_collector_filters_other_objects_and_stale_updates(self):
        class Context:
            def __init__(self, value): self.value = value
            async def __aenter__(self): return self.value
            async def __aexit__(self, *args): return False

        def event(object_id, frame, label='person'):
            return {'type': 'event', 'event': {'payload': json.dumps({'after': {
                'id': object_id, 'camera': 'snug', 'label': label,
                'snapshot': {'frame_time': frame}}})}}

        messages = [{'type': 'auth_required'}, {'type': 'auth_ok'}, {'success': True},
                    event('other', 1), event('tracked', 1, 'cat'),
                    event('tracked', 1), event('tracked', 1),
                    event('tracked', 2), event('tracked', 3), event('tracked', 4)]

        class Socket:
            async def receive_json(self):
                if not messages:
                    await asyncio.Future()
                return messages.pop(0)
            async def send_json(self, value): pass

        class Session:
            count = 0
            def ws_connect(self, url): return Context(Socket())
            def get(self, url, **kwargs):
                self.count += 1
                out = io.BytesIO()
                Image.new('RGB', (320, 240), (self.count * 30, 40, 50)).save(out, 'JPEG')
                content = out.getvalue()
                class Response:
                    status = 200
                    @property
                    def content(self): return self
                    async def iter_chunked(self, limit):
                        # Deliberately fragmented HTTP body.
                        for offset in range(0, len(content), 128):
                            yield content[offset:offset + 128]
                return Context(Response())

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(module, 'ROOT', Path(directory)):
                session = Session()
                strip = module.SnapshotStrip()
                task = asyncio.create_task(module._collect(
                    session, {'Authorization': 'Bearer test'}, ['tracked'], 'snug', strip))
                try:
                    async with asyncio.timeout(3):
                        while strip.count != 1 or session.count < 5 or messages:
                            await asyncio.sleep(.01)
                finally:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                self.assertEqual(session.count, 5)
                self.assertEqual(strip.count, 1)
                self.assertFalse(messages)

    async def test_cancel_stops_pulse_and_records_bounded_report(self):
        async def wait(*args, **kwargs):
            await asyncio.sleep(100)
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(module, 'ROOT', Path(directory)), patch.object(module, '_collect', wait):
                task = asyncio.create_task(module.collect(None, {}, ['tracked']))
                await asyncio.sleep(.01)
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                self.assertEqual(json.loads((Path(directory) / 'last-session.json').read_text())['images'], 0)
                self.assertFalse([t for t in asyncio.all_tasks()
                                  if 'SnapshotStrip.pulse' in t.get_coro().__qualname__])

    async def test_reuses_sources_and_view_without_touching_live(self):
        config = {'views': [{'id': 'live', 'name': 'Live', 'cameraIds': ['original']}],
                  'cameras': [{'id': 'original', 'name': 'Snug · Live'}]}
        writes = []

        async def api(path, data):
            if path.endswith('cameraGetConfig'):
                return config
            writes.append(data)
            item = data | {'id': str(len(writes))}
            config['views' if path.endswith('cameraPutView') else 'cameras'].append(item)
            return item

        entities = ['camera.test_1']
        first = await module.provision_view(api, 'live', entities)
        self.assertEqual(await module.provision_view(api, 'live', entities), first)
        self.assertEqual(len(writes), 2)
        self.assertEqual(writes[-1]['grid'], 2)
        self.assertTrue(writes[-1]['showCameraNames'])
        self.assertEqual(writes[-1]['cameraIds'][0], 'original')
        self.assertEqual(config['views'][0], {'id': 'live', 'name': 'Live', 'cameraIds': ['original']})


if __name__ == '__main__':
    unittest.main()
