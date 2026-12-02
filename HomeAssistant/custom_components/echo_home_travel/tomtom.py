"""One summary-only request yields live ETA and a same-route free-flow baseline."""
import asyncio
import time


def normalize_routes(payload):
    routes = []
    for item in payload.get('routes', []):
        summary = item.get('summary', {})
        duration = summary.get('travelTimeInSeconds')
        if not isinstance(duration, (int, float)) or duration <= 0:
            continue
        baseline = summary.get('noTrafficTravelTimeInSeconds')
        live = summary.get('liveTrafficIncidentsTravelTimeInSeconds', duration)
        delay, level = None, 'unknown'
        if isinstance(baseline, (int, float)) and baseline > 0 and isinstance(live, (int, float)):
            delay = max(0, live - baseline) / 60
            normal = baseline / 60
            level = ('heavy' if delay >= max(10, normal * .35)
                     else 'moderate' if delay >= max(5, normal * .20) else 'clear')
        routes.append({'duration': duration / 60, 'distance': summary.get('lengthInMeters', 0) / 1000,
                       'baseline_minutes': baseline / 60 if isinstance(baseline, (int, float)) else None,
                       'traffic_level': level, 'delay_minutes': round(delay, 1) if delay is not None else None,
                       'provider': 'tomtom'})
    return sorted(routes, key=lambda route: route['duration'])


class TomTomRoutes:
    def __init__(self, session, key_loader):
        self.session, self.key_loader = session, key_loader
        self.lock = asyncio.Lock()
        self.cache = {}
        self.retry_after = 0

    async def get_routes(self, origin, destination):
        async with self.lock:
            now = time.monotonic()
            cache_key = (origin, destination)
            cached = self.cache.get(cache_key)
            if cached and now - cached[0] < 60:
                return cached[1]
            if now < self.retry_after:
                return {'routes': [], 'error': 'routing_temporarily_limited'}
            key = await self.key_loader()
            if not key:
                return {'routes': [], 'error': 'tomtom_key_missing'}
            try:
                url = f'https://api.tomtom.com/routing/1/calculateRoute/{origin}:{destination}/json'
                async with self.session.get(url, params={
                    'key': key, 'traffic': 'true', 'departAt': 'now', 'travelMode': 'car',
                    'routeType': 'fastest', 'maxAlternatives': 0,
                    'routeRepresentation': 'summaryOnly', 'computeTravelTimeFor': 'all',
                }, timeout=25) as response:
                    if response.status in (401, 403):
                        self.retry_after = now + 300
                        return {'routes': [], 'error': 'tomtom_key_rejected'}
                    if response.status == 429:
                        self.retry_after = now + 900
                        return {'routes': [], 'error': 'routing_temporarily_limited'}
                    response.raise_for_status()
                    routes = normalize_routes(await response.json())
                result = {'routes': routes, 'error': '' if routes else 'route_not_found'}
                self.cache[cache_key] = (time.monotonic(), result)
                self.cache = dict(list(self.cache.items())[-8:])
                return result
            except Exception:
                # Request URLs include both the key and locations. Never log them.
                self.retry_after = now + 60
                return {'routes': [], 'error': 'traffic_unavailable'}
