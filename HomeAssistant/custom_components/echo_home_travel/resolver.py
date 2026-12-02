"""Small, persistent destination cache; never sends the origin to geocoding."""
import asyncio
import hashlib
import time


class DestinationResolver:
    def __init__(self, session, store, endpoint, cache):
        self.session, self.store, self.endpoint = session, store, endpoint
        self.cache = cache or {}
        self.lock = asyncio.Lock()
        self.last_request = 0.0

    async def resolve(self, destination):
        key = hashlib.sha256(' '.join(destination.casefold().split()).encode()).hexdigest()
        async with self.lock:
            cached = self.cache.get(key)
            if cached and (cached.get('coordinates') or time.time() - cached['time'] < 86400):
                return {k: v for k, v in cached.items() if k != 'time'}
            await asyncio.sleep(max(0, 1.1 - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            try:
                async with self.session.get(self.endpoint, params={
                    'q': destination, 'format': 'jsonv2', 'limit': 1,
                }, headers={'User-Agent': 'EchoHomeTravel/1.1 (https://abhighosh.co.uk)'},
                   timeout=15) as response:
                    response.raise_for_status()
                    matches = await response.json()
                if matches:
                    lat, lon = float(matches[0]['lat']), float(matches[0]['lon'])
                    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                        raise ValueError('Invalid coordinates')
                    result = {'coordinates': f'{lat}, {lon}', 'error': ''}
                else:
                    result = {'coordinates': '', 'error': 'destination_not_found'}
            except (Exception,):
                # Do not log request URLs: they contain destination text.
                result = {'coordinates': '', 'error': 'address_lookup_unavailable'}
            self.cache[key] = {**result, 'time': time.time()}
            self.cache = dict(list(self.cache.items())[-128:])
            await self.store.async_save(self.cache)
            return result
