# Guest Wi-Fi QR

The Echo dashboard has a shared, read-only Guest Wi-Fi pane. Configure the
existing router credentials in **Panel Configuration → Guest Wi-Fi**. This
does not create or change the network. Supports WPA personal, an SSID of up to
32 UTF-8 bytes, and an ASCII password of 8–63 characters. Blank or invalid
settings hide the QR; changes regenerate it locally after two seconds.

## Deployment

The normal compose mounts `packages` and `dashboards` read-only. Add these
view includes to the respective runtime dashboards under `views:`:

```yaml
# /config/echo-dashboard.yaml
- !include dashboards/guest-wifi-view.yaml
# /config/panel-dashboard.yaml
- !include dashboards/guest-wifi-settings-view.yaml
```

Generate the initial private image before loading the package:

```sh
docker exec homeassistant python /config/packages/guest_wifi_qr.py --placeholder
```

Validate and restart Home Assistant to load the package. Add the native
**Local File** integration, name **Guest WiFi QR**, file
`/config/guest-wifi/qr.png`. It should create `camera.guest_wifi_qr`.
The integration is stored in Home Assistant's normal local config entries.

## Privacy and limitations

- No remote QR service, additional container or router API is used.
- QR file is outside `/config/www`, with directory mode 700 and file mode 600;
  Local File camera access requires HA authentication or a camera access token.
- Credentials restore in Home Assistant's local state storage, not Git. Both
  helpers are excluded from Recorder; the updating automation stores no traces.
- Password mode masks the editor, **not** the underlying state. HA users and
  backups may access the credentials. Anyone who can scan the QR can recover
  them. This is not a security boundary for a future restricted guest user.
- Renderer reuses an existing owner refresh token internally for a local API
  call; no new token is issued for storage and no secrets are shell arguments.
- `segno` and Pillow are already bundled in the deployed HA image; check their
  availability if moving to a different runtime.

Run payload tests with:

```sh
python3 -m unittest discover -s HomeAssistant/tests -p 'test_guest_wifi_qr.py' -v
```
