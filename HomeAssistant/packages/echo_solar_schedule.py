"""Store local sunrise/sunset times in the native Echo Shows fleet schedule."""
import asyncio
from datetime import datetime, timedelta
import json
from pathlib import Path
from zoneinfo import ZoneInfo


def schedule_entries(rising, setting, timezone):
    # Native schedules have minute precision. Don't reveal Weather Mood before
    # sunrise or leave it showing past sunset due to truncation.
    rising = rising.astimezone(timezone)
    setting = setting.astimezone(timezone)
    if rising.second or rising.microsecond:
        rising += timedelta(minutes=1)
    if rising.date() != setting.date() or rising >= setting:
        raise ValueError('Invalid daylight interval; previous schedule retained')
    return [{'at': rising.strftime('%H:%M'), 'mode': 'weather_mood'},
            {'at': setting.strftime('%H:%M'), 'mode': 'clock'}]


def solar_schedule(config, now=None):
    from astral import Observer
    from astral.sun import sunrise, sunset
    timezone = ZoneInfo(config['time_zone'])
    today = (now or datetime.now(timezone)).astimezone(timezone).date()
    observer = Observer(config['latitude'], config['longitude'], config['elevation'])
    return schedule_entries(sunrise(observer, today, timezone),
                            sunset(observer, today, timezone), timezone)


async def main():
    import aiohttp
    admin = json.loads(Path('/config/echo-guest/kiosk-admin.json').read_text())['echo_show_1']
    auth = json.loads(Path('/config/.storage/auth').read_text())['data']
    owner = next(u['id'] for u in auth['users'] if u.get('is_owner'))
    refresh = next(t for t in auth['refresh_tokens'] if t['user_id'] == owner
                   and t.get('token_type') == 'normal')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
        async with session.post('http://127.0.0.1:8123/auth/token', data={
            'grant_type': 'refresh_token', 'refresh_token': refresh['token'],
            'client_id': refresh['client_id'],
        }) as response:
            response.raise_for_status()
            headers = {'Authorization': 'Bearer ' + (await response.json())['access_token']}

        async def ha(path):
            async with session.get('http://127.0.0.1:8123/api/' + path, headers=headers) as response:
                response.raise_for_status()
                return await response.json()

        schedule = solar_schedule(await ha('config'))
        base = (await ha('states/' + admin['admin_sensor']))['state'].rstrip('/')
        if base in ('', 'unknown', 'unavailable'):
            base = admin['last_url'].rstrip('/')

        async def kiosk(path, patch=None):
            async with session.request('GET' if patch is None else 'PATCH', base + '/api/' + path,
                    headers={'Authorization': 'Bearer ' + admin['token']}, json=patch) as response:
                response.raise_for_status()
                result = await response.json()
                if result.get('ok') is False or result.get('errors') or result.get('rejected'):
                    raise RuntimeError('Kiosk rejected solar schedule')
                return result

        identity = await kiosk('fleet/identity')
        if identity.get('id') != admin['kiosk_id'] or not identity.get('leader'):
            raise RuntimeError('Solar schedule target is not the enrolled fleet leader')
        settings = {v['key']: v.get('value') for v in (await kiosk('settings'))['settings']}
        profile = next(p for p in json.loads(settings['fleet.profiles']) if p['name'] == 'Echo Shows')
        keys = ('screensaver.schedule', 'screensaver.schedule_enabled')
        if 'Screensaver' not in profile['categories'] or set(keys).intersection(profile['excluded']):
            raise RuntimeError('Native schedule must be shared in the Echo Shows profile')
        if settings.get('screensaver.weather_preview'):
            print('Weather preview active; retaining existing schedule')
            return
        desired = dict(zip(keys, (json.dumps(schedule), True)))
        # Compare schedule structurally: native apps may normalise JSON spacing.
        patch = {k: v for k, v in desired.items() if settings.get(k) != v}
        if json.loads(settings.get('screensaver.schedule') or '[]') == schedule:
            patch.pop('screensaver.schedule', None)
        if patch:
            backup = Path('/config/echo-guest/solar-schedule-before.json')
            if not backup.exists():
                backup.write_text(json.dumps({k: settings.get(k) for k in keys}))
                backup.chmod(0o600)
            await kiosk('settings', patch)
            verified = {v['key']: v.get('value') for v in (await kiosk('settings'))['settings']}
            if not verified.get(keys[1]) or json.loads(verified.get(keys[0]) or '[]') != schedule:
                raise RuntimeError('Native solar schedule read-back mismatch')
        print(('Updated' if patch else 'Unchanged') + ' fleet solar schedule: Weather Mood ' +
              schedule[0]['at'] + ', clock ' + schedule[1]['at'])


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except Exception as error:
        # Upstream exception messages may contain URLs or credentials.
        print('Solar schedule update failed safely: ' + type(error).__name__)
        raise SystemExit(1) from None
