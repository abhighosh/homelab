#!/usr/bin/env python3
"""Boot-only recovery of two reviewed containers; never restart Docker."""
import argparse
import fcntl
import json
from pathlib import Path
import socket
import struct
import subprocess
import time

STATE = Path('/run/pi-network-boot-recovery')
BACKUP_LOCK = Path('/run/lock/pi-settings-backup.lock')
ROOT = Path('/home/abhi/Docker')
TARGETS = (
    ('adguard-home', 'adguardhome', 'AdguardHome/docker-compose.yml', 'adguard'),
    ('nginxproxymanager-app-1', 'nginxproxymanager', 'NginxProxyManager/docker-compose.yml', 'app'),
)


def run(argv, *, timeout=20):
    # Do not log raw inspect, command lines, credentials, or application logs.
    return subprocess.check_output(argv, text=True, timeout=timeout, stderr=subprocess.PIPE)


def local_addresses():
    return {a['local'] for link in json.loads(run(['/usr/sbin/ip', '-j', 'address']))
            for a in link.get('addr_info', [])}


def inspect(name):
    # Whitelist only the fields needed for recovery.
    fmt = ('{"state":{{json .State}},"networks":{{json .NetworkSettings.Networks}},'
           '"project":{{json (index .Config.Labels "com.docker.compose.project")}}}')
    return json.loads(run(['/usr/bin/docker', 'inspect', '--format', fmt, name]))


def network_attached(info):
    net = (info.get('networks') or {}).get('proxy') or {}
    return bool(net.get('IPAddress') and net.get('Gateway') and net.get('EndpointID'))


def ready(info):
    state = info['state']
    return (state.get('Running') is True and not state.get('Restarting')
            and network_attached(info)
            and state.get('Health', {}).get('Status') == 'healthy')


def recover_container(target):
    name, project, compose, service = target
    info = inspect(name)
    if info['project'] != project:
        raise RuntimeError('Unexpected Compose owner: ' + name)
    if ready(info):
        return True
    state = info['state']
    if state.get('Restarting'):
        print(name + ': already restarting; deferred', flush=True)
        return False
    if not state.get('Running'):
        print(name + ': retrying startup after address readiness', flush=True)
        run(['/usr/bin/docker', 'start', name], timeout=45)
        info = inspect(name)
    if not network_attached(info):
        # Observed after failed port binding: docker start can report success
        # while the container has no network endpoint. Recreate only this
        # service with existing images, preserving the Compose data mounts.
        print(name + ': rebuilding missing proxy-network attachment', flush=True)
        run(['/usr/bin/docker', 'compose', '-p', project, '-f', str(ROOT / compose),
             'up', '-d', '--no-deps', '--no-build', '--pull', 'never',
             '--force-recreate', service], timeout=90)
        info = inspect(name)
    # Never restart a running, attached container merely for slow health checks.
    return ready(info)


def dns_ready():
    ident = b'\x52\x19'
    query = ident + bytes.fromhex('01000001000000000000')
    query += b'\x09abhighosh\x02co\x02uk\x00' + bytes.fromhex('00010001')
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(3)
        sock.connect(('192.168.0.220', 53))
        sock.send(query)
        reply = sock.recv(4096)
    return (len(reply) >= 12 and reply[:2] == ident and reply[3] & 15 == 0
            and struct.unpack('!H', reply[6:8])[0] > 0)


def proxy_ready():
    code = run(['/usr/bin/curl', '--silent', '--show-error', '--max-time', '8',
                '--resolve', 'abhighosh.co.uk:443:100.99.54.40',
                '--output', '/dev/null', '--write-out', '%{http_code}',
                'https://abhighosh.co.uk'], timeout=10)
    return code == '200'


def consumer_dns_ready():
    """Verify real consumers, not just the DNS server's own readiness.

    Explicit Compose DNS prevents stale public resolvers being captured during
    boot. Never restart consumers on probe failure: defer completion and log
    the affected service for review, without interrupting active automations.
    """
    probes = (
        ('homeassistant', 'python', '-c',
         'import socket; socket.getaddrinfo("frigate.abhighosh.co.uk",443)'),
        ('homepage', 'node', '-e',
         'require("dns").promises.resolve4("frigate.abhighosh.co.uk")'
         '.catch(()=>process.exit(1))'),
    )
    success = True
    for probe in probes:
        try:
            run(['/usr/bin/docker', 'exec', *probe], timeout=10)
        except (OSError, subprocess.SubprocessError):
            print(probe[0] + ': internal DNS not ready; check Compose DNS if persistent', flush=True)
            success = False
    return success


def retry_hive_if_startup_timeout():
    """One supported integration reload only for this boot's observed timeout.

    Real credential errors without a timeout are not reloaded or bypassed.
    The helper never changes heating modes, setpoints, accounts or tokens.
    """
    uptime = float(Path('/proc/uptime').read_text().split()[0])
    result = subprocess.run(['/usr/bin/docker', 'logs', '--since',
                             str(int(time.time() - uptime)), 'homeassistant'],
                            capture_output=True, text=True, timeout=20)
    if result.returncode:
        raise RuntimeError('Home Assistant logs unavailable')
    logs = result.stdout + result.stderr
    if 'Hive API request timed out' not in logs:
        return
    snippet = r'''
import asyncio,json
from pathlib import Path
import aiohttp
async def main():
 a=json.loads(Path('/config/.storage/auth').read_text())['data']
 owner=next(u['id'] for u in a['users'] if u.get('is_owner'))
 t=next(t for t in a['refresh_tokens'] if t['user_id']==owner and t.get('token_type')=='normal')
 async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=35)) as s:
  async with s.post('http://127.0.0.1:8123/auth/token',data={'grant_type':'refresh_token','refresh_token':t['token'],'client_id':t['client_id']}) as r:
   r.raise_for_status();token=(await r.json())['access_token']
  async with s.ws_connect('http://127.0.0.1:8123/api/websocket') as w:
   await w.receive_json();await w.send_json({'type':'auth','access_token':token});await w.receive_json()
   await w.send_json({'id':1,'type':'config_entries/get','domain':'hive'})
   result=await w.receive_json()
   if not result.get('success'):raise RuntimeError('Hive state lookup failed')
  for entry in result['result']:
   if entry['state']=='setup_error' and entry.get('reason')=='could not authenticate':
    async with s.post('http://127.0.0.1:8123/api/config/config_entries/entry/'+entry['entry_id']+'/reload',headers={'Authorization':'Bearer '+token}) as r:
     r.raise_for_status();print('Hive: reloaded after startup network timeout')
   else: print('Hive: no timeout recovery needed; state='+entry['state'])
asyncio.run(main())
'''
    if not (STATE / 'hive-reload-attempted').exists():
        (STATE / 'hive-reload-attempted').touch(mode=0o600)
        result = subprocess.run(['/usr/bin/docker', 'exec', '-i', 'homeassistant',
                                 'python', '-'], input=snippet, capture_output=True,
                                text=True, timeout=45)
        if result.returncode:
            print('Hive startup check failed; review integration manually', flush=True)
        else:
            print(result.stdout.strip(), flush=True)


def main(recover=False):
    if not recover:
        print(json.dumps({t[0]: {'ready': ready(inspect(t[0])),
                                  'network_attached': network_attached(inspect(t[0]))}
                          for t in TARGETS}))
        return 0
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (STATE / 'complete').exists() or (STATE / 'paused').exists():
        return 0
    # Share the backup's lock: do not fight an intentional consistency pause.
    with BACKUP_LOCK.open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('Backup active; boot recovery deferred', flush=True)
            return 0
        if not {'192.168.0.220', '100.99.54.40'} <= local_addresses():
            print('Waiting for local LAN/Tailscale addresses; other containers remain independent', flush=True)
            return 0
        checks = [recover_container(t) for t in TARGETS]
        if all(checks) and dns_ready() and proxy_ready() and consumer_dns_ready():
            retry_hive_if_startup_timeout()
            (STATE / 'complete').touch(mode=0o600)
            print('Boot recovery complete: DNS, proxy and consumer resolution healthy; no further checks this boot', flush=True)
        else:
            print('Waiting for service readiness; will retry', flush=True)
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recover', action='store_true')
    args = parser.parse_args()
    try:
        raise SystemExit(main(args.recover))
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print('Boot recovery deferred: ' + type(error).__name__, flush=True)
        raise SystemExit(1) from None
