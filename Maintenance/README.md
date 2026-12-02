# Container maintenance — 2 November 2026

For the 9 November power-cut/startup-order repair, see
[PI_NETWORK_BOOT.md](PI_NETWORK_BOOT.md). Installation requires the documented
sudo command; it does not restart Docker or reboot the host.

For the separate weekly SD-card backup space/recovery repair, see
[PI_BACKUP.md](PI_BACKUP.md). The replacement requires the documented sudo
installation; preparing the files alone does not change the system job.

Scope: always-on services on `pi5-01` and `ubuntu-nas`. Desktop development
stacks were not woken or changed. This is separate from the host OS updates
completed and reboot-verified earlier today.

## Applied updates

| Service | Previous | Current |
| --- | --- | --- |
| Homepage | 1.13.1 | 2.7.0 |
| Homepage Docker socket proxy | 0.4.2 | 0.5.0 |
| Glances, Pi and NAS | 4.5.4 | 4.5.8-full |
| ntfy | 2.26.0 | 2.37.1 |
| Open WebUI | 0.9.4 | 0.12.5 |
| Uptime Kuma | 2.3.2 (floating `2`) | 2.5.9 |
| AdGuard Home | 0.107.74 | 0.107.79 |
| Nginx Proxy Manager | 2.14.0 | 2.16.0 |
| Komodo Core and both Periphery agents | 2.2.x | 2.3.4 |
| Komodo MongoDB | 8.2.9 | 8.2.12 |
| Omada Controller | 6.2 branch | 6.3.0.111 |
| Scrypted | 0.145.0 | 0.147.0 |
| Nest MediaMTX relay | 1.16.3 | 1.21.3 |
| Camera-view nginx proxy | floating 1.29-alpine | 1.29.8-alpine |
| Nest custom image base | Frigate 0.17.2 | Frigate 0.18.2 |
| Artwork Python base | 3.13.15 | 3.13.18 (Bookworm) |

Mosquitto remains 2.0.22, with the current rebuilt upstream image pulled and
deployed. MariaDB was already 11.4.13: pinned the compose reference to that
version, with no database recreation or restart needed. Scrypted's reviewed
stable image is now pinned by digest in Compose; the running image was verified
as server 0.147.0. The voice-service immutable pins still match upstream `latest`.

Home Assistant 2026.10.4, patched Music Assistant 2.10.9 and Frigate 0.18.2 were
left running. RomM 5.4.1 was not changed again. Artwork application code, direct
dependency pins, artwork assets and display firmware were not changed. The
Nest pipeline settings, timestamp, single Starling input and QSV encoding were
preserved. No access-point firmware updates or network reconfiguration occurred.

Homepage's optional new authentication was not enabled: existing tailnet-only
access through NPM and allowed-host validation remain in place. The proxy uses
only Cloudflare DNS certificates; its plugin loaded after the upgrade.

## Backups and rollback

Private backups are under `/home/abhi/Docker/Maintenance/backups/` on the host
running the respective service, excluded from source control. Directory names
include the container and UTC timestamp. Each stateful application backup was
taken while that application was stopped, then gzip and tar integrity checked.
Komodo Core was stopped while its MongoDB data was backed up.

`rollback.json` records the **original running image reference and ID**. Where
present, the copied Compose file may already contain the planned new tag: use
the original image recorded in `rollback.json` when constructing a rollback.
Archives include the explicit application paths passed to the helper, not ROMs
or Frigate recordings. Keep private archives private: they include credentials,
certificates, pairing state and/or databases.

For rollback, stop the affected service, restore its matching application data
and old image together, and then start and verify it. Do not downgrade an image
against a migrated database. Do not restore the entire homelab at once.

The two custom pre-update images remain tagged on the NAS:

- `frigate-nest-transcoder:pre-20261102`
- `epaperartwork-e1001-artwork:pre-20261102`

The Nest relay/proxy pre-update Compose and image IDs are saved separately in
`backups/frigate-support-20261102/` on the NAS. No image/volume pruning was run.

## Verification

- Pi containers healthy (speech-to-phrase has no configured Docker healthcheck).
- Komodo API reports both hosts OK, with all always-on stacks present.
- All NAS containers healthy; recording disk mounted; Intel GPU detector active.
- Six cameras processing near 5 fps and fresh recording segments indexed.
- Nest image passed a two-second synthetic QSV encoding test without connecting
  another Starling client; required `discard-corrupted-frames` property checked.
- Artwork image passed all 24 existing offline regression tests before deployment.
- Proxy config validates; database integrity OK; all 15 proxy hosts retained.
- Cloudflare Certbot plugin loads. No forced certificate renewal was performed.
- Main proxied web endpoints return HTTP 200.
- Open WebUI SQLite integrity OK, one user and 45 chats present.
- HA Hive, Hue, Sonos, MQTT, Frigate, Music Assistant and both Wyoming entries loaded.
- Scrypted motion watchdog state survives recreation and reports Outside online.
  This is not proof of a new HKSV cloud recording; actual motion is needed for that.

Official release notes were reviewed from the respective upstream GitHub releases,
including Homepage's v2.0 authentication change, NPM's Certbot migration warning,
and TP-Link's 6.3.0.111 controller compatibility notes. No beta or major database
upgrade was selected. This maintenance is not a full vulnerability scan.
