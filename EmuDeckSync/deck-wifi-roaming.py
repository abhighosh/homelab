#!/usr/bin/python3
"""Apply a runtime-only home Wi-Fi scan policy; never reconnect or save secrets."""
import json
import pathlib
import subprocess
import sys

PROFILE = "9b046be2-874d-4136-ab26-148de79e9c25"
SSID = "Greyhound-Main-5G+"
POLICY = '"simple:30:-75:86400"'
STATE = pathlib.Path('/run/deck-wifi-roaming.json')


def run(*args):
    # The supplicant must see our reply socket. A socket in systemd's
    # PrivateTmp is writable but invisible to the external daemon.
    if args[0] == 'wpa_cli':
        args = (args[0], '-s', '/run', *args[1:])
    return subprocess.check_output(args, text=True, timeout=8).strip()


def apply(restore=False):
    active = run('nmcli', '-g', 'GENERAL.CON-UUID', 'device', 'show', 'wlan0')
    if active != PROFILE:
        return 'Skipped: not the normal home Wi-Fi profile'
    status = dict(line.split('=', 1) for line in
                  run('wpa_cli', '-i', 'wlan0', 'status').splitlines() if '=' in line)
    if status.get('wpa_state') != 'COMPLETED' or status.get('ssid') != SSID:
        return 'Skipped: home connection not ready'
    network = status.get('id', '')
    if not network.isdecimal():
        raise RuntimeError('No valid active supplicant network ID')
    current = run('wpa_cli', '-i', 'wlan0', 'get_network', network, 'bgscan')
    saved = json.loads(STATE.read_text()) if STATE.exists() else {}
    if restore:
        if current != POLICY:
            return 'Nothing to restore: custom policy not active'
        if saved.get('profile') != PROFILE or 'original' not in saved:
            raise RuntimeError('No baseline saved; reconnect normal Wi-Fi to restore defaults')
        target = saved['original']
    else:
        if current == POLICY:
            return 'Verified: home roaming policy active'
        if current != 'FAIL' and not (current.startswith('"') and current.endswith('"')):
            raise RuntimeError('Unexpected scan policy response; leaving Wi-Fi unchanged')
        STATE.write_text(json.dumps({'profile': PROFILE,
                                     'original': '""' if current == 'FAIL' else current}))
        STATE.chmod(0o600)
        target = POLICY
    if run('wpa_cli', '-i', 'wlan0', 'set_network', network, 'bgscan', target) != 'OK':
        raise RuntimeError('Wi-Fi software rejected policy')
    if run('wpa_cli', '-i', 'wlan0', 'get_network', network, 'bgscan') != target:
        raise RuntimeError('Policy read-back verification failed')
    return 'Restored original scan policy' if restore else 'Applied and verified home roaming policy'


if __name__ == '__main__':
    try:
        result = apply('--restore' in sys.argv)
        if '--quiet' not in sys.argv or result.startswith(('Applied', 'Restored')):
            print(result)
    except (subprocess.SubprocessError, OSError, ValueError, RuntimeError) as error:
        print(f'Roaming policy not applied: {error}', file=sys.stderr)
        sys.exit(1)
