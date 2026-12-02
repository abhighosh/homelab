#!/usr/bin/env python3
"""Reconcile Komodo metadata only; never deploy, stop, or pull applications.

The explicit reimport-migrated operation recreates five metadata records after
detaching them from all hosts. It does not remove any containers or host files.
"""
import argparse
import json
import os
import stat
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CREDENTIALS = ROOT / 'komodo/secrets/audit-api.json'


def api(category, kind, **params):
    if stat.S_IMODE(CREDENTIALS.stat().st_mode) & 0o077:
        raise RuntimeError('API credential file must have mode 0600')
    credentials = json.loads(CREDENTIALS.read_text())
    request = urllib.request.Request(
        'https://komodo.abhighosh.co.uk/' + category,
        data=json.dumps({'type': kind, 'params': params}).encode(),
        headers={'Content-Type': 'application/json', 'X-Api-Key': credentials['key'],
                 'X-Api-Secret': credentials['secret']},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        # Do not print server payloads/configs: they may contain secrets.
        raise RuntimeError(f'{kind}: HTTP {error.code}') from None


def desired_config(item):
    config = {
        'server_id': item['server'], 'swarm_id': '', 'project_name': item['project'],
        'files_on_host': True, 'run_directory': item['directory'], 'file_paths': item['files'],
        'repo': '', 'linked_repo': '', 'file_contents': '',
        'environment': '', 'env_file_path': item.get('env_file', '.env'),
        'additional_env_files': [], 'auto_update': False,
        'auto_pull': not item.get('local_build', False) and not item.get('monitor_only', False),
        'poll_for_updates': item.get('poll_for_updates', True),
        'webhook_enabled': False, 'webhook_force_deploy': False,
        'destroy_before_deploy': False, 'run_build': item.get('local_build', False),
        'ignore_services': item.get('ignore_services', []),
    }
    if item.get('profiles'):
        # Keep the real .env (HA token) untouched. Komodo's tiny separate env
        # file only enables the already-running recognition profile.
        config.update(env_file_path='.komodo-profile.env',
                      additional_env_files=[{'path': '.env', 'track': False}],
                      environment='COMPOSE_PROFILES=' + ','.join(item['profiles']) + '\n')
    if item.get('monitor_only'):
        config['pre_deploy'] = {'path': '', 'command': '/bin/false\n', 'shell_mode': False}
    return config


def resource_id(resource):
    return resource.get('id') or resource['_id']['$oid']


def snapshot():
    backup = {'servers': api('read', 'ListFullServers'), 'stacks': api('read', 'ListFullStacks')}
    destination = CREDENTIALS.parent / f'audit-before-{time.time_ns()}.json'
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as output:
        json.dump(backup, output, indent=2)
    print('Saved private pre-change snapshot:', destination.name)
    return backup


def enroll():
    pem = subprocess.check_output(
        ['ssh', '-o', 'BatchMode=yes', 'abhi@ubuntu-nas',
         'docker exec komodo-periphery cat /config/keys/periphery.pub'], text=True)
    public_key = ''.join(line.strip() for line in pem.splitlines() if not line.startswith('-----'))
    servers = api('read', 'ListFullServers')
    existing = next((s for s in servers if s['name'] == 'ubuntu-nas'), None)
    if existing:
        # Do not silently replace an existing trusted identity.
        raise RuntimeError('NAS server already exists; inspect its public key before re-enrollment')
    api('write', 'CreateServer', name='ubuntu-nas', public_key=public_key,
        config={'enabled': True, 'stats_monitoring': True, 'auto_prune': False,
                'send_unreachable_alerts': True, 'region': 'Always-on NAS'})
    print('Registered ubuntu-nas with its SSH-verified public key')


def reconcile(apply):
    data = snapshot() if apply else {
        'servers': api('read', 'ListFullServers'), 'stacks': api('read', 'ListFullStacks')}
    servers = {s['name']: s for s in data['servers']}
    stacks = {s['name']: s for s in data['stacks']}
    for item in json.loads((ROOT / 'inventory.json').read_text())['stacks']:
        wanted = desired_config(item)
        if item['server'] not in servers:
            raise RuntimeError('Server not enrolled: ' + item['server'])
        wanted['server_id'] = resource_id(servers[item['server']])
        current = stacks.get(item['name'])
        changes = {key: value for key, value in wanted.items()
                   if current is None or current['config'].get(key) != value}
        print(('Update' if current else 'Create'), item['name'], 'on', item['server'],
              'fields:', ', '.join(changes) or '(already matched)')
        if apply and changes:
            if current:
                api('write', 'UpdateStack', id=resource_id(current), config=changes)
            else:
                api('write', 'CreateStack', name=item['name'], config=wanted)
    # Retain the desktop and development resources, but do not call a sleeping
    # gaming/development computer an unhealthy always-on server.
    desktop = servers.get('ubuntu-desktop')
    if apply and desktop:
        api('write', 'UpdateServer', id=resource_id(desktop), config={
            'enabled': False, 'send_unreachable_alerts': False})
        print('Preserved ubuntu-desktop and its development resources; disabled always-on monitoring')


def verify():
    for name in ['Local', 'ubuntu-nas']:
        state = api('read', 'GetServerState', server=name)
        containers = api('read', 'ListDockerContainers', server=name)
        print(name, json.dumps(state), 'containers:', len(containers))
        for container in containers:
            print(' ', container.get('name'), container.get('state'))
    for stack in api('read', 'ListStacks'):
        info = stack['info']
        print('Stack', stack['name'], info.get('state'), 'missing files:', info.get('missing_files'))


def reimport_migrated():
    """Clear obsolete deployed-service snapshots without any container action.

    Komodo 2.2.0 prefers deployed_services over the new file's service list.
    Its DeleteStack normally stops a running stack, so detach and read back
    both possible targets BEFORE deletion. The verified 2.2.0 pre_delete hook
    has no remote operation for SwarmOrServer::None.
    """
    snapshot()
    for name in ['openwebui', 'frigate', 'scrypted', 'romm', 'glances']:
        original = api('read', 'GetStack', stack=name)
        if not any('UbuntuDesktop/' in file.get('path', '')
                   for file in original.get('info', {}).get('deployed_contents', [])):
            print('No historical desktop deployment to replace:', name)
            continue
        api('write', 'UpdateStack', id=name, config={'server_id': '', 'swarm_id': ''})
        detached = api('read', 'GetStack', stack=name)
        if detached['config']['server_id'] or detached['config']['swarm_id']:
            raise RuntimeError('Refusing to delete an attached Stack: ' + name)
        api('write', 'DeleteStack', id=name)
        api('write', 'CreateStack', name=name, config=original['config'])
        print('Reimported metadata only:', name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['enroll', 'plan', 'apply', 'verify', 'reimport-migrated'])
    arguments = parser.parse_args()
    if arguments.operation == 'enroll':
        snapshot()
        enroll()
    elif arguments.operation == 'verify':
        verify()
    elif arguments.operation == 'reimport-migrated':
        reimport_migrated()
    else:
        reconcile(arguments.operation == 'apply')
