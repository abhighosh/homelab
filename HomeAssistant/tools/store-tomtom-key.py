"""Store the server-side TomTom key without shell history or terminal echo."""
import getpass
import os
from pathlib import Path
import re


def main():
    destination = Path(__file__).resolve().parents[1] / 'config/echo-travel/tomtom-api-key'
    key = getpass.getpass('Paste TomTom Routing API key (hidden): ').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,256}', key):
        raise SystemExit('That does not look like an API key. Nothing saved.')
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if destination.exists():
        raise SystemExit('A key file already exists. Nothing overwritten; tell me so I can check it safely.')
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as handle:
        handle.write(key + '\n')
    print('TomTom key saved privately. You can now reply “done”.')


if __name__ == '__main__':
    main()
