"""Read Echo music history using the existing HA integration credentials.

Runs inside Home Assistant. No credentials are copied or printed.
"""
import asyncio
from collections import Counter
import hashlib
import json

from music_assistant_client import MusicAssistantClient


def add_labels(items):
    """Stable, unnumbered selector labels; distinguish same-named releases."""
    # HA trims template states, but not select options. Normalise both at the
    # source so playlist names with trailing whitespace cannot become unknown.
    names = [item['name'].strip() or 'Untitled' for item in items]
    counts = Counter(names)
    labels = []
    for item, name in zip(items, names):
        label = name
        if counts[label] > 1:
            label += f" ({item['type'].title()})"
        # HA entity states are limited to 255 characters.
        label = label if len(label) <= 245 else label[:244] + '…'
        labels.append(label)
    label_counts = Counter(labels)
    for item, label in zip(items, labels):
        if label_counts[label] > 1 or label == 'Choose recent music…':
            suffix = hashlib.sha256(item['uri'].encode()).hexdigest()[:8]
            label = f'{label} · {suffix}'
        item['label'] = label
    return items


def queue_mix_seed(queue):
    """Use the playing queue's source, never the unrelated recent selector."""
    current = (queue.get('current_item') or {}).get('media_item') or {}
    if current.get('media_type') == 'radio':
        return ''
    for item in queue.get('sources') or []:
        if item.get('media_type') == 'radio':
            return ''
        if item.get('media_type') in ('playlist', 'album', 'artist', 'track', 'genre'):
            return item.get('uri') or ''
    return current.get('uri', '') if current.get('media_type') == 'track' else ''


async def read_history():
    with open('/config/.storage/core.config_entries') as source:
        entries = json.load(source)['data']['entries']
    config = next(entry['data'] for entry in entries
                  if entry['domain'] == 'music_assistant')
    async with MusicAssistantClient(config['url'], None, token=config['token']) as client:
        users = await client.send_command('auth/users')
        user_id = next(user['user_id'] for user in users
                       if user['username'].lower() == 'echo panels')
        items = await client.send_command(
            # The deployed MA database omits its SQL LIMIT when limit is zero.
            'music/recently_played_items', limit=0,
            media_types=['album', 'playlist', 'radio'], userid=user_id,
            fully_played_only=False, user_initiated_only=True,
        )
        result = []
        seen = set()
        for item in items:
            # Keep the newest occurrence if history contains repeat plays.
            if item['uri'] in seen:
                continue
            seen.add(item['uri'])
            sources = []
            if item['provider'].startswith('spotify'):
                sources = [item['provider']]
            elif item['provider'] == 'library':
                # Resolve local library mappings, without calling Spotify.
                full = await client.send_command(
                    'music/item', media_type=item['media_type'],
                    item_id=item['item_id'], provider_instance_id_or_domain='library',
                )
                sources = [mapping['provider_instance']
                           for mapping in full.get('provider_mappings', [])
                           if mapping.get('available', True)]
            result.append({'name': item['name'], 'uri': item['uri'],
                           'type': item['media_type'],
                           'available': item.get('available', True),
                           'spotify_sources': [s for s in sources if s.startswith('spotify')]})
        # Piggyback a small queue-status snapshot on the existing history poll.
        # Dynamic mixes force shuffle on; HA's media-player state omits that lock.
        queues = await client.send_command('player_queues/all')
        return {'status': 'ok', 'items': add_labels(result),
                'queues': {queue['queue_id']: {'is_dynamic': queue.get('is_dynamic', False),
                                             'autoplay_enabled': queue.get('autoplay_enabled'),
                                             'mix_seed': queue_mix_seed(queue)}
                           for queue in queues}}


if __name__ == '__main__':
    try:
        result = asyncio.run(asyncio.wait_for(read_history(), timeout=15))
    except Exception:
        # Never log exception text: upstream errors may include auth material.
        result = {'status': 'unavailable', 'items': []}
    print(json.dumps(result))
