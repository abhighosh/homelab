"""Preflight normal container playback without stopping any player."""
import asyncio
import base64
import json
import sys

from music_assistant_client import MusicAssistantClient


async def prepare(uri):
    with open('/config/.storage/core.config_entries') as source:
        entries = json.load(source)['data']['entries']
    config = next(e['data'] for e in entries if e['domain'] == 'music_assistant')
    provider, path = uri.split('://', 1)
    kind, item_id = path.split('/', 1)
    async with MusicAssistantClient(config['url'], None, token=config['token']) as client:
        if kind == 'album':
            tracks = await client.music.get_album_tracks(item_id, provider)
        elif kind == 'playlist':
            tracks = await client.music.get_playlist_tracks(item_id, provider)
        else:
            # Radio URLs are checked by the actual player when opened.
            return {'ready': True}
        return {'ready': any(t.is_playable for t in tracks)}


if __name__ == '__main__':
    try:
        uri = base64.b64decode(sys.argv[1], validate=True).decode('utf-8')
        result = asyncio.run(asyncio.wait_for(prepare(uri), timeout=25))
    except Exception:
        result = {'ready': False}
    print(json.dumps(result))
