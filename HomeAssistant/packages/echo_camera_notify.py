"""Event-only native camera alerts for enrolled owner-mode Echo Shows."""
import asyncio
import base64
import json
from pathlib import Path

from echo_camera_auto_view import REGISTRY, CAMERAS, enrolled_devices, owner_mode
from echo_camera_snapshot_setup import NAMES


async def notify_device(key, admin, ha, kiosk, payload):
    if not owner_mode(await ha('input_boolean.' + key + '_guest_mode')):
        return 'guest or unknown mode'
    if await ha('light.' + key + '_screen') != 'on':
        return 'screen asleep or unavailable'
    if (await kiosk('fleet/identity')).get('id') != admin['kiosk_id']:
        raise RuntimeError('Notification target identity mismatch')
    # A mode change during discovery must suppress the alert too.
    if not owner_mode(await ha('input_boolean.' + key + '_guest_mode')):
        return 'guest or unknown mode'
    if await ha('light.' + key + '_screen') != 'on':
        return 'screen put to sleep during discovery'
    await kiosk('commands/showNotification', payload)
    return 'notified'


async def main(payload):
    import aiohttp
    camera = payload.get('camera')
    if camera not in CAMERAS:
        raise ValueError('Unknown camera')
    objects = payload.get('objects') or []
    if not isinstance(objects, list) or not objects or not all(isinstance(x, str) and x.replace('_', '').isalnum() for x in objects):
        raise ValueError('Invalid detection labels')
    registry = json.loads(REGISTRY.read_text())
    auth = json.loads(Path('/config/.storage/auth').read_text())['data']
    owner = next(u['id'] for u in auth['users'] if u.get('is_owner'))
    token = next(t for t in auth['refresh_tokens'] if t['user_id'] == owner and t.get('token_type') == 'normal')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
        async with session.post('http://127.0.0.1:8123/auth/token', data={
            'grant_type':'refresh_token', 'refresh_token':token['token'], 'client_id':token['client_id'],
        }) as response:
            response.raise_for_status()
            headers = {'Authorization':'Bearer ' + (await response.json())['access_token']}

        async def ha(entity):
            async with session.get('http://127.0.0.1:8123/api/states/' + entity, headers=headers) as response:
                response.raise_for_status()
                return (await response.json())['state']

        if await ha('input_boolean.echo_camera_alerts_enabled') != 'on' or await ha('input_boolean.echo_' + camera + '_notify') != 'on':
            return {'result':'notifications disabled'}
        notification = {'title':NAMES[camera],
            'message':', '.join(sorted(x.replace('_',' ').title() for x in objects)) + ' detected',
            'duration':3, 'type':'warning', 'scale':1, 'icon':'mdi:cctv',
            'chime':await ha('input_boolean.echo_camera_alert_sound') == 'on',
            'chime_file':'', 'volume':0, 'image':''}

        async def send(key):
            admin = registry[key]
            try:
                base = (await ha(admin['admin_sensor'])).rstrip('/')
                if base in ('', 'unknown', 'unavailable'):
                    return {'device':key, 'result':'offline'}

                async def kiosk(path, data=None):
                    async with session.request('GET' if data is None else 'POST', base + '/api/' + path,
                            headers={'Authorization':'Bearer '+admin['token']}, json=data) as response:
                        response.raise_for_status()
                        result = await response.json()
                        if result.get('ok') is False:
                            raise RuntimeError('Native notification rejected')
                        return result.get('data', result)

                return {'device':key, 'result':await notify_device(key,admin,ha,kiosk,notification)}
            except Exception as error:
                return {'device':key, 'result':'skipped safely', 'error':type(error).__name__}
        return await asyncio.gather(*(send(key) for key in enrolled_devices(registry)))


if __name__ == '__main__':
    import sys
    try:
        print(json.dumps(asyncio.run(main(json.loads(base64.b64decode(sys.argv[1], validate=True))))))
    except Exception as error:
        print('Camera notification failed safely: ' + type(error).__name__)
        raise SystemExit(1) from None
