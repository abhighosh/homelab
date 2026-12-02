"""Cached destination geocoding and shared TomTom/Waze travel estimates."""
import re
from pathlib import Path
import voluptuous as vol
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType
from .resolver import DestinationResolver
from .traffic import add_traffic_comparison
from .tomtom import TomTomRoutes

DOMAIN = 'echo_home_travel'
CONFIG_SCHEMA = vol.Schema({DOMAIN: vol.Any(None, vol.Schema({
    vol.Optional('geocoding_url', default='https://nominatim.openstreetmap.org/search'): cv.url,
    vol.Optional('provider', default='waze'): vol.In(['waze', 'tomtom']),
    vol.Optional('tomtom_key_file', default='/config/echo-travel/tomtom-api-key'): cv.string,
}))}, extra=vol.ALLOW_EXTRA)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Resolve destinations separately; send origin only to the routing provider."""
    store = Store(hass, 1, DOMAIN + '_destinations')
    resolver = DestinationResolver(async_get_clientsession(hass), store,
        (config.get(DOMAIN) or {}).get('geocoding_url', 'https://nominatim.openstreetmap.org/search'),
        await store.async_load())
    settings = config.get(DOMAIN) or {}

    def read_key():
        try:
            return Path(settings.get('tomtom_key_file', '/config/echo-travel/tomtom-api-key')).read_text().strip()
        except OSError:
            return ''

    async def load_key():
        return await hass.async_add_executor_job(read_key)

    tomtom = TomTomRoutes(async_get_clientsession(hass), load_key)

    async def resolve(call):
        destination = call.data['destination'].strip()
        if not destination or destination in ('unknown', 'unavailable'):
            return {'coordinates': '', 'error': 'not_configured'}
        if destination.startswith('zone.'):
            state = hass.states.get(destination)
            if state and state.attributes.get('latitude') is not None and state.attributes.get('longitude') is not None:
                return {'coordinates': f"{state.attributes['latitude']}, {state.attributes['longitude']}", 'error': ''}
            return {'coordinates': '', 'error': 'destination_not_found'}
        if re.fullmatch(r'-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?', destination):
            lat, lon = map(float, destination.split(','))
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return {'coordinates': f'{lat}, {lon}', 'error': ''}
            return {'coordinates': '', 'error': 'destination_not_found'}
        return await resolver.resolve(destination)

    hass.services.async_register(DOMAIN, 'resolve_destination', resolve,
        schema=vol.Schema({vol.Required('destination'): cv.string}),
        supports_response=SupportsResponse.ONLY)

    async def travel_times(call):
        resolved = await resolve(call)
        if not resolved['coordinates']:
            return {'routes': [], 'error': resolved['error']}
        start = call.data.get('origin', '').strip()
        if not start:
            configured = hass.states.get('input_text.echo_travel_origin')
            start = str(getattr(configured, 'state', '') or '').strip()
        if start in ('', 'unknown', 'unavailable'):
            start = 'zone.home'
        # An exact starting point never goes through destination geocoding.
        # Keep the earlier privacy guarantee: no Home address sent to Nominatim.
        try:
            if start.startswith('zone.'):
                home = hass.states.get(start)
                latitude, longitude = float(home.attributes['latitude']), float(home.attributes['longitude'])
            else:
                latitude, longitude = (float(v.strip()) for v in start.split(','))
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise ValueError('Invalid start coordinates')
        except (AttributeError, KeyError, ValueError, TypeError):
            return {'routes': [], 'error': 'origin_unavailable'}
        origin = f'{latitude},{longitude}'
        if settings.get('provider', 'waze') == 'tomtom':
            try:
                destination = ','.join(str(float(v)) for v in resolved['coordinates'].split(','))
            except (KeyError, ValueError, TypeError):
                return {'routes': [], 'error': 'origin_unavailable'}
            return await tomtom.get_routes(origin, destination)
        try:
            parameters = {
                'origin': origin, 'destination': resolved['coordinates'],
                'region': 'eu', 'units': 'metric', 'vehicle_type': 'car', 'realtime': True,
                'base_coordinates': {'latitude': latitude, 'longitude': longitude},
            }
            result = await hass.services.async_call('waze_travel_time', 'get_travel_times',
                parameters, blocking=True, return_response=True, context=call.context)
            baseline = {}
            try:
                baseline = await hass.services.async_call('waze_travel_time', 'get_travel_times',
                    {**parameters, 'realtime': False}, blocking=True, return_response=True, context=call.context)
            except Exception:
                pass  # A missing baseline must not discard a valid live ETA.
            add_traffic_comparison((result or {}).get('routes', []), (baseline or {}).get('routes', []))
            return {**(result or {'routes': []}), 'error': ''}
        except Exception:
            return {'routes': [], 'error': 'traffic_unavailable'}

    # Keep coordinates as a string: YAML templates otherwise reinterpret
    # "latitude, longitude" as a tuple before the native service validates it.
    hass.services.async_register(DOMAIN, 'get_travel_times', travel_times,
        schema=vol.Schema({vol.Required('destination'): cv.string,
                          vol.Optional('origin', default=''): cv.string}),
        supports_response=SupportsResponse.ONLY)
    return True
