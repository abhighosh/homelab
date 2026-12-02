"""Generate a private guest Wi-Fi QR inside HA, without secret shell arguments.

Uses the existing local owner session to read just the two helpers. Output is
outside /config/www and is served by HA's authenticated Local File camera.
"""
import argparse
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlencode
from urllib.request import Request, urlopen

OUTPUT = Path('/config/guest-wifi/qr.png')


def wifi_payload(ssid, password):
    """WPA/WPA2/WPA3 personal credentials, escaped for the Wi-Fi QR format."""
    if not ssid or len(ssid.encode('utf-8')) > 32:
        raise ValueError('SSID must contain 1–32 UTF-8 bytes')
    if not 8 <= len(password) <= 63 or not password.isascii():
        raise ValueError('Password must contain 8–63 ASCII characters')
    if any(ord(c) < 32 or ord(c) == 127 for c in ssid + password):
        raise ValueError('Control characters are not supported')

    def escape(value):
        return ''.join('\\' + c if c in '\\;,:"' else c for c in value)

    return f'WIFI:T:WPA;S:{escape(ssid)};P:{escape(password)};;'


def read_helpers():
    auth = json.loads(Path('/config/.storage/auth').read_text())['data']
    owner = next(user['id'] for user in auth['users'] if user.get('is_owner'))
    refresh = next(token for token in auth['refresh_tokens']
                   if token['user_id'] == owner and token.get('token_type') == 'normal')
    body = urlencode({'grant_type': 'refresh_token',
                      'refresh_token': refresh['token'],
                      'client_id': refresh['client_id']}).encode()
    with urlopen(Request('http://127.0.0.1:8123/auth/token', data=body), timeout=10) as response:
        token = json.load(response)['access_token']
    headers = {'Authorization': 'Bearer ' + token}
    values = []
    for entity in ('input_text.guest_wifi_ssid', 'input_text.guest_wifi_password'):
        request = Request('http://127.0.0.1:8123/api/states/' + entity, headers=headers)
        with urlopen(request, timeout=10) as response:
            state = json.load(response)['state']
        values.append('' if state in ('unknown', 'unavailable') else state)
    return values


def render(payload, output=OUTPUT):
    # Libraries are already included with this HA installation.
    from PIL import Image, ImageDraw, ImageFont
    import segno

    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(output.parent, 0o700)
    fd, temporary = tempfile.mkstemp(prefix='.qr-', suffix='.png', dir=output.parent)
    os.close(fd)
    try:
        if payload:
            qr = segno.make(payload, micro=False, error='m')
            qr.save(temporary, kind='png', scale=12, border=4,
                    dark='black', light='white')
        else:
            image = Image.new('RGB', (600, 600), 'white')
            draw = ImageDraw.Draw(image)
            font = ImageFont.load_default(size=25)
            draw.text((300, 300), 'Guest Wi-Fi not configured',
                      font=font, fill='black', anchor='mm')
            image.save(temporary, format='PNG')
        os.chmod(temporary, 0o600)
        os.replace(temporary, output)
    finally:
        Path(temporary).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--placeholder', action='store_true')
    args = parser.parse_args()
    payload = None
    failed = False
    if not args.placeholder:
        try:
            payload = wifi_payload(*read_helpers())
        except ValueError:
            pass  # Blank/invalid settings safely clear an earlier QR.
        except Exception:
            failed = True
    try:
        render(payload)
    except Exception:
        failed = True
    # No exception text, credentials, payloads, or bearer tokens in logs.
    print(json.dumps({'ready': bool(payload) and not failed}))
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
