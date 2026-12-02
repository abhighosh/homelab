"""Native MA guest-account enrollment, run inside HA by the owner.

Prepares isolated music identities only; does not enable kiosk guest mode.
Passwords/tokens never appear in command output or dashboard helpers.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import secrets

from music_assistant_client import MusicAssistantClient

STORE = Path('/config/echo-guest/accounts.json')
# Deliberately exclude Spotify, dynamic mixes and arbitrary builtin URL playback.
ALLOWED_DOMAINS = {'filesystem_local', 'radiobrowser', 'bbc_sounds', 'radioparadise', 'somafm'}


def validate_sources(providers, source_ids):
    if not source_ids: raise ValueError('At least one approved music source is required')
    by_id = {provider['instance_id']: provider for provider in providers}
    for source_id in source_ids:
        source = by_id.get(source_id)
        if not source or source['domain'] not in ALLOWED_DOMAINS or not source.get('available'):
            raise ValueError('A requested source is missing, unavailable or not guest-approved')
    return sorted(set(source_ids))


async def validate_receiver(client, player, receiver_id):
    if not player:
        raise ValueError('Guest output player is missing')
    if player.get('provider') == 'sendspin':
        if receiver_id and receiver_id != player['player_id']:
            raise ValueError('Receiver identity does not match the player')
        return player['player_id']
    if player.get('provider') != 'universal_player' or not receiver_id:
        raise ValueError('A combined player needs an explicitly enrolled Sendspin receiver')
    linked = await client.send_command('config/players/get_value',
                                      player_id=player['player_id'], key='linked_protocol_ids')
    # A multi-protocol wrapper could expose a different output route later.
    if linked != [receiver_id]:
        raise ValueError('Combined output must contain only the enrolled receiver')
    receiver = await client.send_command('config/players/get', player_id=receiver_id)
    parent = await client.send_command('config/players/get_value',
                                      player_id=receiver_id, key='protocol_parent_id')
    if receiver.get('provider') != 'sendspin' or parent != player['player_id']:
        raise ValueError('Canonical Sendspin receiver relationship is invalid')
    return receiver_id


async def enroll(client, device, player_id, source_ids, stored, receiver_id=None):
    """Idempotent provisioning through native APIs, never raw database writes."""
    if not re.fullmatch(r'echo_show_[1-9][0-9]*', device):
        raise ValueError('Expected a registered echo_show_N device key')
    sources = validate_sources(await client.send_command('providers'), source_ids)
    players = await client.send_command('players/all')
    player = next((p for p in players if p['player_id'] == player_id), None)
    receiver_id = await validate_receiver(client, player, receiver_id)
    username = 'guest-' + device.replace('_', '-')
    users = await client.send_command('auth/users')
    user = next((u for u in users if u['username'] == username), None)
    record = stored.get(device)
    if record and (record.get('player_id', player_id) != player_id or
                   record.get('receiver_id', receiver_id) != receiver_id):
        raise ValueError('Existing device output identity changed; owner reconciliation required')
    if user and (not record or record.get('user_id') != user['user_id']):
        raise ValueError('Existing account is not owned by this enrollment store')
    if record and not user:
        raise ValueError('Stored guest account disappeared; owner reconciliation required')
    if not user:
        user = await client.send_command(
            'auth/user/create', username=username, password=secrets.token_urlsafe(32),
            role='user', display_name=f'Guest {player.get("name") or device.replace("_", " ").title()}',
            player_filter=[player_id], provider_filter=sources,
        )
        # Preserve enough recovery information if token creation subsequently fails.
        record = {'user_id': user['user_id'], 'username': username, 'player_id': player_id,
                  'source_ids': sources}
        stored[device] = record
        save_store(stored)
    await client.send_command('auth/user/update', user_id=user['user_id'],
                              display_name=f'Guest {player.get("name") or device.replace("_", " ").title()}',
                              player_filter=[player_id], provider_filter=sources)
    if not record.get('token'):
        record['token'] = await client.send_command('auth/token/create',
                                                   user_id=user['user_id'], name='Echo guest enrollment')
    record.update(player_id=player_id, receiver_id=receiver_id, source_ids=sources)
    stored[device] = record
    save_store(stored)
    return {'device': device, 'player_id': player_id, 'source_count': len(sources),
            'account_ready': True, 'guest_mode_enabled': False}


def save_store(stored):
    STORE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = STORE.with_suffix('.tmp')
    with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as output:
        json.dump(stored, output)
    temporary.replace(STORE)


async def main(args):
    entries = json.loads(Path('/config/.storage/core.config_entries').read_text())['data']['entries']
    config = next(e['data'] for e in entries if e['domain'] == 'music_assistant')
    stored = json.loads(STORE.read_text()) if STORE.exists() else {}
    async with MusicAssistantClient(config['url'], None, token=config['token']) as client:
        return await enroll(client, args.device, args.player, args.source, stored, args.receiver)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', required=True)
    parser.add_argument('--player', required=True)
    parser.add_argument('--receiver', help='Verified Sendspin child ID for a combined player')
    parser.add_argument('--source', action='append', required=True)
    try:
        print(json.dumps(asyncio.run(main(parser.parse_args()))))
    except Exception:
        # Upstream errors may carry request/auth details; keep logs free of secrets.
        raise SystemExit('Enrollment failed; no guest mode enabled. Check sources, receiver and account ownership.')
