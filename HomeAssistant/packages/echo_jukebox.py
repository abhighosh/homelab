"""On-demand Music Assistant search/queue bridge. No new service or polling daemon."""
import argparse
import asyncio
import base64
import fcntl
import json
from pathlib import Path

PLAYERS = {'Kitchen': 'media_player.kitchen', 'Snug': 'media_player.snug',
           'Master Bedroom - Echo Show': 'media_player.echo_show_1',
           'Study - Echo Show': 'media_player.echo_show_2', 'Kitchen - Echo Show': 'media_player.echo_show_3', 'Ground Floor Hall - Echo Show': 'media_player.echo_show_4', 'Guest Double Bedroom - Echo Show': 'media_player.echo_show_5', 'Second Floor Green Bedroom - Echo Show': 'media_player.echo_show_6', 'Kitchen - Echo Show 8': 'media_player.echo_show_7'}
KINDS = ('track', 'album', 'playlist', 'radio')
OPTIONS = ('replace', 'next', 'add')


def valid_uri(uri):
    if not isinstance(uri, str) or len(uri) > 1000 or '://' not in uri:
        return False
    provider, path = uri.split('://', 1)
    return (provider not in ('http', 'https', 'file', 'rtsp', 'radio_playlist')
            and '/' in path and path.split('/', 1)[0] in KINDS
            and bool(path.split('/', 1)[1]))


def result_item(item):
    artists = ', '.join(a.get('name', '') for a in item.get('artists', []))
    return {'name': item.get('name', 'Untitled').strip() or 'Untitled',
            'uri': item['uri'], 'type': item.get('media_type', 'track'),
            'artist': artists or item.get('version', ''),
            'available': item.get('available', True)}


async def toggle_autoplay(client, queue_id):
    """Change only the live queue's continuation setting, never its playback."""
    from echo_recent_music import queue_mix_seed
    queues = await client.send_command('player_queues/all')
    queue = next((q for q in queues if q['queue_id'] == queue_id), {})
    if queue.get('is_dynamic'):
        raise ValueError('Existing mix: press Play selection once to use Autoplay and shuffle')
    if not queue_mix_seed(queue):
        raise ValueError('Autoplay unavailable for this queue')
    if not isinstance(queue.get('autoplay_enabled'), bool):
        raise ValueError('Autoplay state unavailable; try again')
    enabled = not queue['autoplay_enabled']
    await client.send_command('player_queues/autoplay', queue_id=queue_id,
                              autoplay_enabled=enabled)
    queues = await client.send_command('player_queues/all')
    updated = next((q for q in queues if q['queue_id'] == queue_id), {})
    if updated.get('autoplay_enabled') is not enabled:
        raise ValueError('Autoplay change not confirmed; refresh before trying again')
    return {'ok': True, 'autoplay_enabled': enabled,
            'message': 'Autoplay on' if enabled else 'Autoplay off'}


async def edit_queue(ma, queue_id, action, payload):
    """Use stable item IDs, validate the live queue and never move its current item."""
    queues = await ma.send_command('player_queues/all')
    queue = next((q for q in queues if q['queue_id'] == queue_id), {})
    index = queue.get('current_index')
    offset = max(0, index or 0)
    raw = await ma.send_command('player_queues/items', queue_id=queue_id, limit=100, offset=offset)
    item_id = payload.get('item_id')
    position = next((n for n, item in enumerate(raw) if item['queue_item_id'] == item_id), None)
    if position is None:
        raise ValueError('Item has already played or been removed — refresh the queue')
    current = ((index is not None and position == 0)
               or item_id == (queue.get('current_item') or {}).get('queue_item_id'))
    if action == 'play_item':
        if current:
            return 'Already the current track'
        await ma.send_command('player_queues/play_index', queue_id=queue_id, index=item_id)
        return 'Playback requested'
    if current:
        raise ValueError('The currently playing item cannot be changed here')
    if action == 'remove':
        await ma.send_command('player_queues/delete_item', queue_id=queue_id, item_id_or_index=item_id)
        return 'Removed from queue'
    if action == 'play_next':
        target = 1 if index is not None else 0
        if position == target:
            return 'Already next in queue'
        buffered = queue.get('index_in_buffer')
        if buffered is not None and offset + target <= buffered:
            raise ValueError('The next track is already buffered by the speaker and cannot be replaced yet')
        try:
            # MA's pos_shift=0 shortcut targets current_index when idle, then
            # silently rejects that position if the current item is committed.
            # An explicit relative shift works consistently in idle/paused/play.
            await ma.send_command('player_queues/move_item', queue_id=queue_id,
                                  queue_item_id=item_id, pos_shift=target - position)
        except Exception as exc:
            raise ValueError('Could not move this track; Music Assistant may already have buffered it') from exc
        return 'Moved to play next'
    direction = payload.get('direction')
    if type(direction) is not int or direction not in (-1, 1):
        raise ValueError('Invalid queue move')
    target = position + direction
    if (target < 0 or target >= len(raw) or (index is not None and target == 0)
            or raw[target]['queue_item_id'] == (queue.get('current_item') or {}).get('queue_item_id')):
        raise ValueError('Cannot move past the current track or the end of the queue')
    if payload.get('neighbour_id') != raw[target]['queue_item_id']:
        raise ValueError('Queue order changed — refresh and try again')
    try:
        await ma.send_command('player_queues/move_item', queue_id=queue_id,
                              queue_item_id=item_id, pos_shift=direction)
    except Exception as exc:
        raise ValueError('Could not move this track; Music Assistant may already have buffered it') from exc
    return 'Moved up' if direction == -1 else 'Moved down'


def queue_artwork(ma, item):
    """Use MA's existing image mapping; no extra metadata or artwork lookup."""
    image = item.get('image') or (item.get('media_item') or {}).get('image')
    if isinstance(image, str):
        return image if image.startswith(('http://', 'https://')) else None
    if isinstance(image, dict):
        try:
            from music_assistant_models.media_items import MediaItemImage
            url = ma.get_image_url(MediaItemImage.from_dict(image))
            return url if url.startswith(('http://', 'https://')) else None
        except (AttributeError, KeyError, TypeError, ValueError, AssertionError):
            pass
    return None


async def queue_snapshot(ma, queue_id, entity):
    queues = await ma.send_command('player_queues/all')
    queue = next((q for q in queues if q['queue_id'] == queue_id), {})
    index = queue.get('current_index')
    offset = max(0, index or 0)
    raw = await ma.send_command('player_queues/items', queue_id=queue_id, limit=60, offset=offset)
    items = []
    for n, item in enumerate(raw):
        media = item.get('media_item') or {}
        items.append({'id': item['queue_item_id'], 'name': media.get('name') or item.get('name', 'Untitled'),
            'artist': ', '.join(a.get('name', '') for a in media.get('artists', [])),
            'image': queue_artwork(ma, item),
            'current': index is not None and n + offset == index,
            'can_move_up': n > (1 if index is not None else 0),
            'can_play_next': n > (1 if index is not None else 0),
            'can_move_down': n + offset + 1 < (queue.get('items') or offset + len(raw))})
    return {'ok': True, 'items': items, 'queue': queue_id,
            'total': max(0, (queue.get('items') or len(items)) - offset),
            'player': entity, 'dynamic': queue.get('is_dynamic', False)}


def queue_change_visible(snapshot, action, payload):
    items = snapshot['items']
    ids = [item['id'] for item in items]
    item_id = payload.get('item_id')
    if action == 'remove':
        return item_id not in ids
    if item_id not in ids:
        return False
    position = ids.index(item_id)
    if action == 'play_item':
        return items[position]['current']
    if action == 'play_next':
        return position == (1 if items and items[0]['current'] else 0)
    neighbour = payload.get('neighbour_id')
    if neighbour not in ids:
        return False
    return (position < ids.index(neighbour)) == (payload.get('direction') == -1)


async def run(payload):
    import aiohttp
    from music_assistant_client import MusicAssistantClient
    from echo_guest_music import approved_item, device_key
    scope = payload.get('scope', 'owner')
    if scope != 'owner':
        device_key(scope)
    action = payload.get('action')
    if action not in ('search', 'queue', 'enqueue', 'remove', 'move', 'play_item', 'play_next', 'autoplay'):
        raise ValueError('Invalid jukebox action')
    auth = json.loads(Path('/config/.storage/auth').read_text())['data']
    owner = next(u['id'] for u in auth['users'] if u.get('is_owner'))
    refresh = next(t for t in auth['refresh_tokens'] if t['user_id'] == owner and t.get('token_type') == 'normal')
    entries = json.loads(Path('/config/.storage/core.config_entries').read_text())['data']['entries']
    config = next(e['data'] for e in entries if e['domain'] == 'music_assistant')
    guest = scope != 'owner'
    account = json.loads(Path('/config/echo-guest/accounts.json').read_text())[scope] if guest else None
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as http:
        async with http.post('http://127.0.0.1:8123/auth/token', data={
                'grant_type': 'refresh_token', 'refresh_token': refresh['token'],
                'client_id': refresh['client_id']}) as r:
            r.raise_for_status()
            headers = {'Authorization': 'Bearer ' + (await r.json())['access_token']}

        async def state(entity):
            async with http.get('http://127.0.0.1:8123/api/states/' + entity, headers=headers) as r:
                r.raise_for_status()
                return await r.json()

        if guest:
            if (await state('input_boolean.' + scope + '_guest_mode'))['state'] != 'on':
                raise ValueError('Guest music is only available in guest mode')
            entity = 'media_player.' + scope
            player_id = account['player_id']
        else:
            owner_device = payload.get('owner_device')
            if owner_device:
                device_key(owner_device)
                enrolled = json.loads(Path('/config/echo-guest/kiosk-admin.json').read_text())
                if owner_device not in enrolled:
                    raise ValueError('Unknown owner Echo')
            selector = ('input_select.' + owner_device + '_owner_media_player'
                        if owner_device else 'input_select.echo_media_player')
            selected = (await state(selector))['state']
            if payload.get('selection') and payload['selection'] != selected:
                raise ValueError('Speaker changed — try again on the selected speaker')
            entity = PLAYERS.get(selected)
            if not entity:
                raise ValueError('Select a Music Assistant speaker first')
            registry = json.loads(Path('/config/.storage/core.entity_registry').read_text())['data']['entities']
            player_id = next(e['unique_id'] for e in registry if e['entity_id'] == entity and e['platform'] == 'music_assistant')
        player = await state(entity)
        queue_id = player_id if guest else (player['attributes'].get('active_queue') or player_id)
        # Reject stale actions if the speaker selector changed during search.
        if payload.get('player') and payload['player'] != entity:
            raise ValueError('Speaker changed — try again on the selected speaker')
        if payload.get('queue') and payload['queue'] != queue_id:
            raise ValueError('Active queue changed — refresh the queue first')
        async with MusicAssistantClient(config['url'], None,
                token=account['token'] if guest else config['token']) as ma:
            if action == 'autoplay':
                if guest:
                    raise ValueError('Autoplay is only available in owner mode')
                return await toggle_autoplay(ma, queue_id)
            if action == 'search':
                query = str(payload.get('query', '')).strip()
                if not 2 <= len(query) <= 150:
                    raise ValueError('Enter between 2 and 150 characters')
                kind = payload.get('kind', 'all')
                if kind != 'all' and kind not in KINDS:
                    raise ValueError('Invalid search type')
                found = await ma.send_command('music/search', search_query=query,
                    media_types=list(KINDS) if kind == 'all' else [kind], limit=12,
                    library_only=False)
                result, seen = [], set()
                for category in ('tracks', 'albums', 'playlists', 'radio', 'radios'):
                    for item in found.get(category, []):
                        if guest:
                            allowed = approved_item(item, set(account['source_ids']))
                            if not allowed:
                                continue
                            item = item | {'uri': allowed['uri']}
                        if item.get('available', True) and item['uri'] not in seen and valid_uri(item['uri']):
                            seen.add(item['uri']); result.append(result_item(item))
                return {'ok': True, 'items': result[:48], 'player': entity}
            if action == 'queue':
                return await queue_snapshot(ma, queue_id, entity)
            if action in ('remove', 'move', 'play_item', 'play_next'):
                lock_dir = Path('/config/echo-guest/jukebox')
                lock_dir.mkdir(mode=0o700, exist_ok=True)
                import hashlib
                with (lock_dir / (hashlib.sha256(queue_id.encode()).hexdigest() + '.lock')).open('a') as lock:
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        raise ValueError('Queue is being updated — try again shortly') from None
                    message = await edit_queue(ma, queue_id, action, payload)
                    # Read while the same connection and per-queue lock are held.
                    # The UI can paint the confirmed order before clearing busy.
                    snapshot = await queue_snapshot(ma, queue_id, entity)
                    for delay in (0.15, 0.3, 0.5):
                        if queue_change_visible(snapshot, action, payload):
                            break
                        await asyncio.sleep(delay)
                        snapshot = await queue_snapshot(ma, queue_id, entity)
                    if not queue_change_visible(snapshot, action, payload):
                        raise ValueError('Queue change not yet confirmed — refresh to check the latest order')
                return {**snapshot, 'message': message}
            uri, option = payload.get('uri', ''), payload.get('option', '')
            if not valid_uri(uri) or option not in OPTIONS:
                raise ValueError('Invalid music item or queue action')
            item = await ma.send_command('music/item_by_uri', uri=uri)
            if not item.get('available', True):
                raise ValueError('This music item is unavailable')
            if guest:
                allowed = approved_item(item, set(account['source_ids']))
                if not allowed:
                    raise ValueError('Only local music and approved radio are available to guests')
                uri = allowed['uri']
            # Serialize mutations per queue; a double tap must not race another request.
            lock_dir = Path('/config/echo-guest/jukebox')
            lock_dir.mkdir(mode=0o700, exist_ok=True)
            import hashlib
            with (lock_dir / (hashlib.sha256(queue_id.encode()).hexdigest() + '.lock')).open('a') as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise ValueError('Queue is being updated — try again shortly') from None
                if option == 'replace' and not guest:
                    # Preflight containers before stopping another Spotify output.
                    from echo_prepare_music import prepare
                    if not (await prepare(uri))['ready']:
                        raise ValueError('Could not prepare this selection; current music kept')
                    sources = {m['provider_instance'] for m in item.get('provider_mappings', [])
                               if m.get('available', True) and m['provider_instance'].startswith('spotify')}
                    if item.get('provider', '').startswith('spotify'):
                        sources.add(item['provider'])
                    for other_entity in PLAYERS.values():
                        if other_entity == entity: continue
                        other = await state(other_entity)
                        content = other['attributes'].get('media_content_id') or ''
                        if other['state'] in ('playing', 'paused', 'buffering') and content.split('://')[0] in sources:
                            async with http.post('http://127.0.0.1:8123/api/services/media_player/media_stop',
                                headers=headers, json={'entity_id': other_entity}) as r:
                                r.raise_for_status()
                            for _ in range(20):
                                if (await state(other_entity))['state'] not in ('playing', 'paused', 'buffering'): break
                                await asyncio.sleep(.5)
                            else: raise ValueError('Previous speaker has not stopped; try again')
                            await asyncio.sleep(1)
                await ma.send_command('player_queues/play_media', queue_id=queue_id, media=uri,
                    option=option, radio_mode=False,
                    **({} if guest else {'username': 'echo panels'}))
            return {'ok': True, 'player': entity,
                    'message': {'replace': 'Playback requested', 'next': 'Added to play next', 'add': 'Added to queue'}[option]}


if __name__ == '__main__':
    try:
        p = argparse.ArgumentParser(); p.add_argument('payload'); args = p.parse_args()
        payload = json.loads(base64.b64decode(args.payload, validate=True))
        result = asyncio.run(asyncio.wait_for(run(payload), timeout=45))
    except ValueError as exc:
        result = {'ok': False, 'error': str(exc)}
    except Exception as exc:
        result = {'ok': False, 'error': 'Music Assistant request failed (' + type(exc).__name__ + ')'}
    print(json.dumps(result))
