"""Guest-scoped selectors and native MA commands; no arbitrary output/URL routes."""
import asyncio
import argparse
import base64
import json
import re
from pathlib import Path
import sys

from echo_recent_music import add_labels

STORE = Path('/config/echo-guest')


def device_key(value):
    if not re.fullmatch(r'echo_show_[1-9][0-9]*', value):
        raise ValueError('Expected an enrolled echo_show_N device')
    return value


def approved_item(item, sources):
    """Use a concrete approved provider, never an ambiguous merged library URI."""
    mappings = [m for m in item.get('provider_mappings', [])
                if m.get('provider_instance') in sources and m.get('available', True)]
    if not mappings:
        if item.get('provider') not in sources:
            return None
        provider, item_id = item['provider'], item['item_id']
    else:
        m = sorted(mappings, key=lambda m: m['provider_instance'])[0]
        provider, item_id = m['provider_instance'], m['item_id']
    return {'name': item['name'], 'type': item['media_type'],
            'uri': f"{provider}://{item['media_type']}/{item_id}"}


async def catalog(client, account):
    sources = set(account['source_ids'])
    providers = await client.send_command('providers')
    available = {p['instance_id'] for p in providers if p.get('available')}
    sources &= available
    if not sources:
        raise ValueError('Guest music sources are unavailable')
    recent = await client.send_command('music/recently_played_items', limit=0,
        media_types=['album', 'playlist', 'radio'], userid=account['user_id'],
        fully_played_only=False, user_initiated_only=True)
    library = []
    for kind in ('albums', 'playlists', 'radios'):
        library.extend(await client.send_command('music/' + kind + '/library_items',
            provider=sorted(sources), limit=500, summary=False))
    async def adapt(items):
        results, seen = [], set()
        for item in items:
            if item.get('provider') == 'library' and not item.get('provider_mappings'):
                item = await client.send_command('music/item', media_type=item['media_type'],
                    item_id=item['item_id'], provider_instance_id_or_domain='library')
            allowed = approved_item(item, sources)
            if allowed and allowed['uri'] not in seen:
                seen.add(allowed['uri']); results.append(allowed)
        return add_labels(results)
    return {'status': 'ok', 'recent': await adapt(recent), 'library': await adapt(library)}


async def require_guest(device):
    import aiohttp
    auth = json.loads(Path('/config/.storage/auth').read_text())['data']
    owner = next(u['id'] for u in auth['users'] if u.get('is_owner'))
    refresh = next(t for t in auth['refresh_tokens'] if t['user_id'] == owner
                   and t.get('token_type') == 'normal')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as s:
        async with s.post('http://127.0.0.1:8123/auth/token', data={
            'grant_type': 'refresh_token', 'refresh_token': refresh['token'],
            'client_id': refresh['client_id']}) as r:
            token = (await r.json())['access_token']
        async with s.get('http://127.0.0.1:8123/api/states/input_boolean.' + device + '_guest_mode',
                         headers={'Authorization': 'Bearer ' + token}) as r:
            if (await r.json()).get('state') != 'on':
                raise ValueError('Guest playback is disabled in owner mode')


async def run(payload, device='echo_show_1'):
    device_key(device)
    from music_assistant_client import MusicAssistantClient
    entries = json.loads(Path('/config/.storage/core.config_entries').read_text())['data']['entries']
    c = next(e['data'] for e in entries if e['domain'] == 'music_assistant')
    account = json.loads((STORE / 'accounts.json').read_text())[device]
    async with MusicAssistantClient(c['url'], None, token=account['token']) as ma:
        if payload is None:
            result = await catalog(ma, account)
            save = STORE / (device + '-catalog.json')
            from echo_guest_controller import save_private
            save_private(save, result)
            return result
        await require_guest(device)
        action = payload.get('action')
        player_id = account['player_id']  # Never accept an output from the caller.
        if action == 'selection':
            uri = payload.get('uri', '')
            stored = json.loads((STORE / (device + '-catalog.json')).read_text())
            if uri not in {i['uri'] for k in ('recent', 'library') for i in stored[k]}:
                raise ValueError('Choose an approved guest music item')
            if uri.split('://', 1)[0] not in account['source_ids']:
                raise ValueError('Music source is not approved')
            await ma.send_command('player_queues/play_media', queue_id=player_id,
                                  media=uri, option='replace', radio_mode=False)
        elif action in ('play', 'pause', 'stop', 'next', 'previous'):
            await ma.send_command('player_queues/' + action, queue_id=player_id)
        elif action == 'volume':
            level = float(payload['value'])
            if not 0 <= level <= 1: raise ValueError('Invalid volume')
            await ma.send_command('players/cmd/volume_set', player_id=player_id,
                                  volume_level=round(level * 100))
        elif action in ('volume_up', 'volume_down'):
            # Native MA stepping reads current receiver volume and clamps it.
            # Do not derive repeated button presses from a stale HA mirror.
            await ma.send_command('players/cmd/' + action, player_id=player_id)
        elif action == 'mute':
            if not isinstance(payload['value'], bool): raise ValueError('Invalid mute value')
            await ma.send_command('players/cmd/volume_mute', player_id=player_id,
                                  muted=payload['value'])
        elif action == 'shuffle':
            if not isinstance(payload['value'], bool): raise ValueError('Invalid shuffle value')
            await ma.send_command('player_queues/shuffle', queue_id=player_id,
                                  shuffle_enabled=payload['value'])
        else:
            raise ValueError('Unsupported guest command')
        return {'ok': True}


if __name__ == '__main__':
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument('--device', type=device_key, default='echo_show_1')
        parser.add_argument('payload', nargs='?')
        args = parser.parse_args()
        payload = json.loads(base64.b64decode(args.payload)) if args.payload else None
        result = asyncio.run(asyncio.wait_for(run(payload, args.device), timeout=25))
    except ValueError as e:
        result = {'ok': False, 'status': 'unavailable', 'error': str(e), 'recent': [], 'library': []}
    except Exception as e:
        result = {'ok': False, 'status': 'unavailable', 'error': type(e).__name__, 'recent': [], 'library': []}
    print(json.dumps(result))
