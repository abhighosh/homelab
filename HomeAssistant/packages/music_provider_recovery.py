"""Bounded DNS-only Music Assistant provider recovery; no playback commands."""
import asyncio
import fcntl
import json
from pathlib import Path
import time

HOSTS = {
    'spotify': 'accounts.spotify.com',
    'bbc_sounds': 'session.bbc.co.uk',
    'radiobrowser': 'all.api.radio-browser.info',
}
DNS_ERRORS = ('dns server refused query', 'temporary failure in name resolution',
              'name or service not known', 'dns lookup failed', 'dns query timed out')
MAX_ATTEMPTS = 3
WINDOW = 3600
STORE = Path('/config/.storage/music-provider-recovery')


def candidates(configs, loaded, players, history, now):
    # Do not interrupt any currently playing audio, even on unrelated players.
    if any(p.get('playback_state', p.get('state')) == 'playing' for p in players):
        return [], 'playback-active'
    healthy = {p['instance_id'] for p in loaded if p.get('available')}
    result = []
    for config in configs:
        if config.get('domain') not in HOSTS or not config.get('enabled'):
            continue
        instance = config['instance_id']
        if instance in healthy:
            continue
        error = config.get('last_error') or {}
        message = error.get('message', '') if isinstance(error, dict) else str(error)
        if not any(marker in message.lower() for marker in DNS_ERRORS):
            continue
        attempts = [t for t in history.get(instance, []) if now - WINDOW < t <= now]
        if len(attempts) < MAX_ATTEMPTS:
            result.append(config)
    return result, 'checked'


def save_history(history):
    temp = STORE / 'attempts.new'
    temp.write_text(json.dumps(history))
    temp.chmod(0o600)
    temp.replace(STORE / 'attempts.json')


async def recover():
    from music_assistant_client import MusicAssistantClient

    entries = json.loads(Path('/config/.storage/core.config_entries').read_text())['data']['entries']
    config = next(e['data'] for e in entries if e['domain'] == 'music_assistant')
    state_file = STORE / 'attempts.json'
    history = json.loads(state_file.read_text()) if state_file.exists() else {}
    now = time.time()
    history = {k: [t for t in v if now - WINDOW < t <= now] for k, v in history.items()}
    async with MusicAssistantClient(config['url'], None, token=config['token']) as ma:
        configs = await asyncio.wait_for(ma.send_command('config/providers'), 15)
        loaded = await asyncio.wait_for(ma.send_command('providers'), 15)
        players = await asyncio.wait_for(ma.send_command('players/all'), 15)
        healthy = {p['instance_id'] for p in loaded if p.get('available')}
        history = {k: v for k, v in history.items() if k not in healthy and v}
        selected, reason = candidates(configs, loaded, players, history, now)
        results = []
        for candidate in selected:
            domain = candidate['domain']
            instance = candidate['instance_id']
            try:
                await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(HOSTS[domain], 443), 5)
            except (OSError, asyncio.TimeoutError):
                results.append({'provider': domain, 'result': 'dns-not-ready'})
                continue
            # Recheck just before every mutation, not only at the start of the run.
            fresh_loaded = await asyncio.wait_for(ma.send_command('providers'), 15)
            fresh_players = await asyncio.wait_for(ma.send_command('players/all'), 15)
            fresh_config = await asyncio.wait_for(
                ma.send_command('config/providers/get', instance_id=instance), 15)
            allowed, _ = candidates([fresh_config], fresh_loaded, fresh_players, history, time.time())
            if not allowed:
                continue
            history.setdefault(instance, []).append(time.time())
            save_history(history)  # Record before request: timeout must also consume a retry.
            try:
                await asyncio.wait_for(
                    ma.send_command('config/providers/reload', instance_id=instance), 40)
                providers = await asyncio.wait_for(ma.send_command('providers'), 15)
                available = any(p['instance_id'] == instance and p.get('available') for p in providers)
                results.append({'provider': domain, 'result': 'recovered' if available else 'still-unavailable'})
                if available:
                    history.pop(instance, None)
            except Exception as error:
                # Never emit exception text, provider configs, tokens, or stream URLs.
                results.append({'provider': domain, 'result': 'retry-failed', 'error': type(error).__name__})
        save_history(history)
        print(json.dumps({'status': reason, 'actions': results}))


def main():
    STORE.mkdir(mode=0o700, exist_ok=True)
    with (STORE / 'lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('{"status":"already-running"}')
            return
        asyncio.run(asyncio.wait_for(recover(), 210))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps({'status': 'check-failed', 'error': type(error).__name__}))
        raise SystemExit(1)
