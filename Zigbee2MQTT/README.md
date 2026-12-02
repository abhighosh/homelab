# Zigbee2MQTT — Pi / SMLIGHT MR5U

Commissioned 2026-11-04, Zigbee2MQTT 2.14.3. Native Ember driver confirmed
radio firmware 7.4.2 GA (supported; no radio firmware flash required).
SMLIGHT OS updated by owner to stable v3.3.1.

## Architecture

- Pi container → authenticated LAN Mosquitto → existing HA MQTT discovery.
- Ethernet MR5U `192.168.0.26`, MAC `70:AF:09:BD:E0:9C`.
- First radio: `tcp://192.168.0.26:6638`, Ember, 115200, no RTS/CTS.
- New Zigbee network channel 20; Hue remains unchanged on channel 25.
- Second radio, port 7638, left untouched and unused. Do not connect ZHA or
  another client to the first radio. Do not create another Thread network:
  an existing Apple Thread network was discovered, but HA has no dataset yet.
- Omada APs use automatic Wi-Fi channels; channel 20 is a starting point,
  not proof of an interference-free channel. No AP or Hue changes made.
- Reserve the coordinator's address in DHCP; keep it away from APs/USB3 noise.

## Administration

Normal access is <https://zigbee2mqtt.abhighosh.co.uk>, also linked under
Homepage's Home section. NPM forwards HTTP/WebSocket traffic to
`zigbee2mqtt:8080` on the external `proxy` Docker network. NPM's host ports
remain bound to the Pi's Tailscale address only; DNS resolves to that address.
This is not direct LAN-IP access: clients need Tailscale or an existing route
to it. HTTPS is forced and the existing certificate is retained.

Native frontend authentication is enabled via `!secrets.yaml frontend_token`.
Read the private login token on the Pi with:

```sh
cat /home/abhi/Docker/Zigbee2MQTT/data/frontend-token.txt
```

Do not commit or share that file. The token protects the control WebSocket;
the login page/static frontend itself can be served without authentication.
Anonymous WebSockets were verified to close with code 4401, authenticated
connections work. No new NPM access list or public port was created.

Emergency SSH-tunnel access is retained. From your computer:

```sh
ssh -L 8082:127.0.0.1:8082 abhi@pi5-01
```

Then open `http://localhost:8082` and use the same native login token.
Pairing is closed by default. Only enable Permit join briefly when ready to
pair a device; no Hue devices need re-pairing. A mains relay must be installed
safely before pairing; do not work on live wiring.

```sh
docker compose -f /home/abhi/Docker/Zigbee2MQTT/compose.yaml ps
docker logs --tail 50 zigbee2mqtt
```

## Private state and backup

`data/` is ignored by Git and initially mode 0700. The active configuration
and `secrets.yaml` are mode 0600. Zigbee2MQTT persists generated network IDs
and network keys in the active configuration; **never replace it with the
example after commissioning**. Back up the entire private data directory,
including `coordinator_backup.json`, database and credentials, before updates.
The example is only a template for a brand-new installation.

Dedicated MQTT user `zigbee2mqtt` is restricted to its own topic namespace,
publishing HA discovery, and reading HA availability. Existing clients were
preserved using a broker reload, not a broker restart. Previous password file
is private under `Maintenance/backups/zigbee2mqtt-20261104/`.

Restart policy handles process failure/reboot. Komodo tracks the Compose
project with automatic upgrades disabled. If retiring the service, stop its
Compose project first; preserve private data unless deliberately abandoning
the Zigbee network. Removing its MQTT user/ACL is a separate step.
