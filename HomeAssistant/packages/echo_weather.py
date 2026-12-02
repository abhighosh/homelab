"""Small cached Open-Meteo forecast for the shared Echo weather pane.

Uses the public village centre, not Home Assistant credentials or a home address.
Epoch timestamps avoid ambiguous local hours during daylight-saving changes.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import urlopen

CACHE = Path('/config/echo-weather/forecast.json')
PARAMETERS = {
    'latitude': 51.89769, 'longitude': -1.11603,
    'current': 'temperature_2m,relative_humidity_2m,weather_code,is_day,wind_speed_10m',
    'hourly': 'temperature_2m,precipitation_probability,precipitation,weather_code,is_day',
    'daily': 'temperature_2m_max,temperature_2m_min,sunrise,sunset,weather_code,precipitation_sum,precipitation_probability_max',
    'forecast_days': 7, 'timezone': 'Europe/London', 'timeformat': 'unixtime',
}


def condition(code, is_day=True):
    if code == 0:
        return 'sunny' if is_day else 'clear-night'
    if code in (1, 2): return 'partlycloudy'
    if code == 3: return 'cloudy'
    if code in (45, 48): return 'fog'
    if code in (51, 53, 55, 56, 57, 61, 63, 66, 67, 80, 81): return 'rainy'
    if code in (65, 82): return 'pouring'
    if code in (71, 73, 75, 77, 85, 86): return 'snowy'
    if code in (95, 96, 99): return 'lightning-rainy'
    return 'exceptional'


def adapt(payload, now=None):
    now = time.time() if now is None else now
    hourly, current, daily = payload['hourly'], payload['current'], payload['daily']
    rows = []
    for index, stamp in enumerate(hourly['time']):
        if stamp < now - 3600 or stamp > now + 25 * 3600:
            continue
        rows.append({
            'datetime': datetime.fromtimestamp(stamp, timezone.utc).isoformat(),
            'temperature': hourly['temperature_2m'][index],
            'precipitation_probability': hourly['precipitation_probability'][index],
            'precipitation': hourly['precipitation'][index],
            'condition': condition(hourly['weather_code'][index], hourly['is_day'][index]),
            'is_day': bool(hourly['is_day'][index]),
        })
    if not rows: raise ValueError('Empty hourly forecast')
    days = [{
        'datetime': datetime.fromtimestamp(stamp, timezone.utc).isoformat(),
        'temperature': daily['temperature_2m_max'][index],
        'templow': daily['temperature_2m_min'][index],
        'condition': condition(daily['weather_code'][index]),
        'precipitation': daily['precipitation_sum'][index],
        'precipitation_probability': daily['precipitation_probability_max'][index],
    } for index, stamp in enumerate(daily['time'][:7])]
    if not days: raise ValueError('Empty daily forecast')
    return {
        'status': 'ok', 'fetched_at': now, 'forecast': rows, 'daily_forecast': days,
        'temperature': current['temperature_2m'],
        'humidity': current['relative_humidity_2m'],
        'condition': condition(current['weather_code'], current['is_day']),
        'wind_speed': current['wind_speed_10m'],
        'high': daily['temperature_2m_max'][0], 'low': daily['temperature_2m_min'][0],
        'sunrise': daily['sunrise'][0], 'sunset': daily['sunset'][0],
    }


def fetch_forecast():
    try:
        with urlopen('https://api.open-meteo.com/v1/forecast?' + urlencode(PARAMETERS), timeout=15) as response:
            data = adapt(json.load(response))
        CACHE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = CACHE.with_suffix('.tmp')
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as output:
            json.dump(data, output)
        temporary.replace(CACHE)
        return data
    except Exception:
        # Do not turn missing rain probability into zero or label amount as chance.
        try:
            data = json.loads(CACHE.read_text())
            if time.time() - data['fetched_at'] <= 3 * 3600:
                return {**data, 'status': 'cached'}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return {'status': 'unavailable', 'forecast': []}


if __name__ == '__main__':
    print(json.dumps(fetch_forecast()))
