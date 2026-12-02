"""Share Weather Mood contrast through the fleet; preserve local widget sensors."""
import asyncio
import base64
import json
import math
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PALE_CONDITIONS = {'cloudy', 'fog', 'windy-variant', 'exceptional'}
DARK = '40,40,40'
LIGHT = '250,250,250'


def effective_screensaver_mode(settings, now=None):
    """Respect the native daily schedule when colouring local widgets."""
    mode = settings.get('screensaver.mode')
    if not settings.get('screensaver.schedule_enabled'):
        return mode
    try:
        entries = json.loads(settings.get('screensaver.schedule') or '[]')
        timed = []
        for entry in entries:
            hour, minute = map(int, entry['at'].split(':'))
            if 0 <= hour < 24 and 0 <= minute < 60:
                timed.append((hour * 60 + minute, entry['mode']))
        if not timed:
            return mode
        now = now or datetime.now(ZoneInfo('Europe/London'))
        current = now.hour * 60 + now.minute
        timed.sort()
        return next((value for minute, value in reversed(timed) if minute <= current), timed[-1][1])
    except (ValueError, TypeError, KeyError):
        return mode


def clock_colour(condition, sun_state, elevation):
    # Kiosk's weatherMoodNight() switches the base scene using sun.sun.
    # +/-6 degrees controls the twilight tint, NOT the day/night boundary.
    # Keeping dark text down to -6 leaves it on a dark post-sunset scene.
    if sun_state in ('above_horizon', 'below_horizon'):
        daylight = sun_state == 'above_horizon'
    else:
        # Prefer legible white if solar data is missing/invalid. A usable
        # elevation is only a fallback; never override a valid sun state.
        try:
            value = float(elevation)
            daylight = math.isfinite(value) and 0 < value <= 90
        except (TypeError, ValueError):
            daylight = False
    return DARK if condition in PALE_CONDITIONS and daylight else LIGHT


def recolour_widgets(widgets, colour):
    """Change only colour, never per-device entities or widget layout."""
    result = json.loads(json.dumps(widgets))
    for widget in result:
        widget.setdefault('config', {})['color'] = colour
    return result


def state_snapshot(encoded):
    """Receive only the required HA states, not private HA login tokens."""
    return json.loads(base64.b64decode(encoded, validate=True))


async def main(snapshot):
    import aiohttp
    registry = json.loads(Path('/config/echo-guest/kiosk-admin.json').read_text())
    # The enrolled Master Bedroom Echo is the fleet leader; no follower writes.
    admin = registry['echo_show_1']
    # Six sequential offline timeouts must fit within shell_command's 60s limit.
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4)) as session:
        async def state(entity):
            return snapshot.get(entity, {'state': 'unavailable', 'attributes': {}})

        endpoint = (await state(admin['admin_sensor']))['state'].rstrip('/')
        if endpoint in ('unknown', 'unavailable', ''):
            endpoint = admin['last_url'].rstrip('/')
        headers = {'Authorization': 'Bearer ' + admin['token']}

        async def kiosk(path, data=None):
            async with session.request('GET' if data is None else 'PATCH',
                                       endpoint + '/api/' + path,
                                       headers=headers, json=data) as response:
                response.raise_for_status()
                result = await response.json()
                if result.get('ok') is False or result.get('rejected') or result.get('errors'):
                    raise RuntimeError('Kiosk rejected the clock colour update')
                return result

        try:
            identity = await kiosk('fleet/identity')
        except (aiohttp.ClientConnectionError, TimeoutError):
            print('Fleet leader offline; contrast update deferred until next run')
            return
        if identity.get('id') != admin['kiosk_id'] or not identity.get('leader'):
            raise RuntimeError('Enrolled Echo is not the expected fleet leader')
        settings = {x['key']: x.get('value') for x in (await kiosk('settings'))['settings']}
        if settings.get('screensaver.weather_preview'):
            print('Leader weather preview active; preserving preview colours')
            return
        profiles = json.loads(settings.get('fleet.profiles') or '[]')
        profile = next(p for p in profiles if p['name'] == 'Echo Shows')
        if ('Screensaver' not in profile['categories'] or
                any(k in profile['excluded'] for k in
                    ('screensaver.weather_clock_color', 'screensaver.weather_bar_color'))):
            raise RuntimeError('Echo Shows profile must share Weather Mood colours')
        weather = await state(settings.get('screensaver.weather_entity') or 'weather.echo_launton_forecast')
        sun = await state('sun.sun')
        colour = clock_colour(weather['state'], sun['state'], sun['attributes'].get('elevation'))
        desired = {k: colour for k in ('screensaver.weather_clock_color',
                                      'screensaver.weather_bar_color')}
        desired.update({k: colour == LIGHT for k in
                        ('screensaver.weather_clock_shadow', 'screensaver.weather_bar_shadow')})
        if any(k in profile['excluded'] for k in desired):
            raise RuntimeError('Echo Shows profile must share Weather Mood contrast settings')
        patch = {k: value for k, value in desired.items() if settings.get(k) != value}
        if patch:
            await kiosk('settings', patch)
            print('Fleet leader Weather Mood colours updated to ' + colour)
        else:
            print('Fleet leader clock contrast already correct')

        # Widgets are deliberately excluded from fleet sync: their entity IDs
        # identify each Echo's own music sensor. One shared rule handles every
        # normally enrolled device, rather than one automation per Echo.
        failures = []
        for name, local in registry.items():
            try:
                base = (await state(local['admin_sensor']))['state'].rstrip('/')
                if base in ('unknown', 'unavailable', ''):
                    base = local['last_url'].rstrip('/')
                local_headers = {'Authorization': 'Bearer ' + local['token']}
                async with session.get(base + '/api/fleet/identity', headers=local_headers) as response:
                    response.raise_for_status()
                    if (await response.json()).get('id') != local['kiosk_id']:
                        raise RuntimeError('Widget target identity mismatch')
                async with session.get(base + '/api/settings', headers=local_headers) as response:
                    response.raise_for_status()
                    values = {x['key']: x.get('value') for x in (await response.json())['settings']}
                if values.get('screensaver.weather_preview'):
                    continue
                widget_colour = colour if effective_screensaver_mode(values) == 'weather_mood' else LIGHT
                widgets = json.loads(values.get('screensaver.widgets') or '[]')
                updated = recolour_widgets(widgets, widget_colour)
                widget_patch = {}
                if widgets != updated:
                    widget_patch['screensaver.widgets'] = json.dumps(updated)
                if values.get('screensaver.widget_text_shadow') != (widget_colour == LIGHT):
                    widget_patch['screensaver.widget_text_shadow'] = widget_colour == LIGHT
                if widget_patch:
                    async with session.patch(base + '/api/settings', headers=local_headers,
                                             json=widget_patch) as response:
                        response.raise_for_status()
                        result = await response.json()
                        if result.get('ok') is False or result.get('rejected') or result.get('errors'):
                            raise RuntimeError('Widget colour update rejected')
                    print(name + ' widget colours updated; local entities preserved')
            except (aiohttp.ClientConnectionError, TimeoutError):
                print(name + ' offline; widget update deferred until next run')
            except (aiohttp.ClientError, RuntimeError) as error:
                failures.append(name + ': ' + type(error).__name__)
        if failures:
            raise RuntimeError('Widget updates will retry: ' + ', '.join(failures))


if __name__ == '__main__':
    asyncio.run(main(state_snapshot(sys.argv[1])))
