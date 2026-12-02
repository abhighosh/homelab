"""One-off online-only repair queue for the four 25 October enrollments.

Initialize once while the verified leader is online; HA retries pending devices
when their remote-admin sensors reconnect. Empty queues do not make requests.
Only missing passwords on matching existing servers are repaired. No view,
source, guest permission, recording or upstream server setting is changed.
"""
import argparse
import asyncio
import fcntl
import json
from pathlib import Path

from echo_camera_auto_view import REGISTRY, save
from echo_camera_snapshot_setup import camera_template

STORE = Path('/config/echo-guest/auto-camera')
QUEUE = STORE / 'pending-auth-repair.json'
TARGETS = tuple(f'echo_show_{n}' for n in range(3, 7))


def missing_credentials(current, template):
    """Fail closed on changed server identity/address/user; preserve existing secrets."""
    known = {s['id']: s for s in template.get('servers', [])}
    repairs = []
    for target in current.get('servers', []):
        if target.get('password'):
            continue
        source = known.get(target['id'])
        if not source or not source.get('password'):
            raise ValueError('No complete credential source for target server')
        if (target['baseUrl'].rstrip('/') != source['baseUrl'].rstrip('/')
                or target.get('username', '') != source.get('username', '')):
            raise ValueError('Camera server identity/address/user changed; manual review required')
        repairs.append({k: target[k] for k in ('id', 'name', 'baseUrl', 'username', 'allowInvalidCertificate')
                        if k in target} | {'password': source['password']})
    return repairs


async def repair_device(admin, api, template, probe):
    if (await api('fleet/identity'))['id'] != admin['kiosk_id']:
        raise ValueError('Kiosk identity mismatch')
    original = camera_template(await api('config/export'), allow_redacted=True)
    repairs = missing_credentials(original, template)
    for server in repairs:
        await probe(server)
    for server in repairs:
        await api('commands/cameraPutServer', server)
    actual = camera_template(await api('config/export'))
    expected = json.loads(json.dumps(original))
    passwords = {s['id']: s['password'] for s in repairs}
    for server in expected.get('servers', []):
        if server['id'] in passwords:
            server['password'] = passwords[server['id']]
    if actual != expected:
        raise RuntimeError('Camera read-back differs beyond the intended credential repair')
    return len(repairs)


async def main(initialize=False):
    import aiohttp
    STORE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (STORE / 'auth-repair.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        queue = json.loads(QUEUE.read_text()) if QUEUE.exists() else {}
        if not initialize and not queue.get('pending'):
            return
        registry = json.loads(REGISTRY.read_text())
        auth = json.loads(Path('/config/.storage/auth').read_text())['data']
        owner = next(u['id'] for u in auth['users'] if u.get('is_owner'))
        refresh = next(t for t in auth['refresh_tokens'] if t['user_id'] == owner and t.get('token_type') == 'normal')
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
            async with session.post('http://127.0.0.1:8123/auth/token', data={
                    'grant_type':'refresh_token', 'refresh_token':refresh['token'], 'client_id':refresh['client_id']}) as r:
                r.raise_for_status()
                headers = {'Authorization':'Bearer ' + (await r.json())['access_token']}
            async with session.get('http://127.0.0.1:8123/api/states', headers=headers) as r:
                r.raise_for_status()
                states = {s['entity_id']: s['state'] for s in await r.json()}

            def connection(key):
                admin = registry[key]
                base = states.get(admin['admin_sensor'], '').rstrip('/')
                if not base.startswith(('http://', 'https://')):
                    return None
                async def api(path, data=None):
                    async with session.request('GET' if data is None else 'POST', base + '/api/' + path,
                            headers={'Authorization':'Bearer ' + admin['token']}, json=data) as r:
                        r.raise_for_status()
                        value = await r.json()
                        if value.get('ok') is False:
                            raise RuntimeError('Native camera command rejected')
                        return value.get('data', value)
                return api

            if initialize:
                if queue:
                    raise ValueError('Repair queue already initialized; use run')
                leader = connection('echo_show_1')
                if leader is None or (await leader('fleet/identity'))['id'] != registry['echo_show_1']['kiosk_id']:
                    raise ValueError('Verified leader must be online to initialize credentials')
                template = camera_template(await leader('config/export'))
                queue = {'pending':list(TARGETS), 'completed':[],
                         'template':{'servers':template['servers']}}
                save(QUEUE, queue)

            async def probe(server):
                auth_header = aiohttp.encode_basic_auth(server.get('username', ''), server['password'])
                async with session.get(server['baseUrl'].rstrip('/') + '/api/streams',
                        headers={'Authorization':auth_header}) as r:
                    if r.status != 200:
                        raise RuntimeError('Source camera credential did not authenticate')

            for key in list(queue['pending']):
                if key not in TARGETS:
                    raise ValueError('Unexpected repair target')
                api = connection(key)
                if api is None:
                    print(key, 'deferred: offline', flush=True)
                    continue
                try:
                    count = await repair_device(registry[key], api, queue['template'], probe)
                except Exception as error:
                    print(key, 'deferred safely:', type(error).__name__, flush=True)
                    continue
                queue['pending'].remove(key)
                queue['completed'].append(key)
                if not queue['pending']:
                    queue.pop('template', None)
                save(QUEUE, queue)
                print(key, 'verified; missing passwords repaired:', count, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['initialize', 'run'])
    try:
        asyncio.run(main(parser.parse_args().action == 'initialize'))
    except Exception as error:
        print('Camera auth repair stopped safely:', type(error).__name__)
        raise SystemExit(1) from None
