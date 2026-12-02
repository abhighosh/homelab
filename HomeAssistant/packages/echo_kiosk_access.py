"""Obtain native Kiosk admin access privately from the Pi terminal."""
import argparse
import getpass
import json
import os
from pathlib import Path
import tempfile
import urllib.request


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url', required=True)
    p.add_argument('--days', type=int, default=365)
    p.add_argument('--output', type=Path, default=Path('/tmp/echo1-kiosk-token'))
    args = p.parse_args()
    if not 1 <= args.days <= 3650:
        p.error('--days must be between 1 and 3650')
    request = urllib.request.Request(
        args.url.rstrip('/') + '/api/login',
        data=json.dumps({'password': getpass.getpass('Kiosk admin password: '),
                         'ttl_days': args.days}).encode(),
        headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=15) as response:
        token = json.load(response)['token']
    with tempfile.NamedTemporaryFile(mode='w', dir=args.output.parent,
                                     prefix='.kiosk-access-', delete=False) as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(token)
        temporary = f.name
    os.replace(temporary, args.output)
    print('Private controller access ready; token is not displayed.')


if __name__ == '__main__':
    main()
