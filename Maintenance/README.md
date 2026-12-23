# Container maintenance

## 19 December 2026 — Music Assistant stable playback fix

Upgraded only Music Assistant from 2.10.15 to stable 2.11.1 after Kitchen - Sonos
Spotify playback stalled at track boundaries. Production uses the upstream
Soloist 2 fix, not the temporary local buffering backport. BBC station-ID handling
is now fixed upstream too. The reviewed radio-history snapshot and 180-second
media-resolution deadline remain in the derived image; 15 regression tests pass.

Reviewed the release's Guest-role and Sendspin 12 changes against actual accounts
and receivers. Existing per-Echo identities already have filtered User roles;
no promotions, unrestricted accounts or new permissions were added. All six
guest tokens passed speaker-isolation/admin-denial checks, and a direct Spotify
lookup was refused. Online Kitchen Show 8 and Study receivers reconnected with
the same player IDs. The dashboard queue/history bridge and native BBC Radio 4
browse/resolution checks passed. Two automatic Kitchen Sonos track transitions
passed at low volume (seeking near track ends); the existing queue was retained,
then stopped and its original 12% volume restored. No post-test source-stall or
playback errors were found. Longer listening remains a separate acceptance test.

Verified stopped backup on the NAS:
`/home/abhi/Docker/Maintenance/backups/music-assistant-20261219T102635Z/`.
Keep its old image with it: the upgrade migrates music DB 58→76 and auth DB 5→6,
so rollback requires matching old data and image, not an in-place downgrade.
See `UbuntuNAS/MusicAssistant/README.md` for deployment copies and limitations.

## 12 December 2026 — Home Assistant security update

Updated Home Assistant Core from 2026.12.0 to 2026.12.2 following the
`homeassistant_alerts` repair `orjson.markdown_homeassistant`. The alert requests
2026.12.2 or later because that release replaces the vulnerable JSON library.
Only Home Assistant's pinned image changed; other services and the outstanding
Music Assistant timeout changes were left untouched.

A verified stopped `/config` archive, deployment metadata and previous Compose
file are retained privately at
`Maintenance/backups/homeassistant-20261212T105514Z/`. Keep the old image with
this backup; if rollback becomes necessary, restore matching stopped data rather
than assuming newer runtime state is safe to downgrade in place.

Post-update checks: running Core reports 2026.12.2; container healthy; HTTPS
returns 200; Repairs API returns no issues. Hive, Hue, MQTT and Music Assistant
configuration entries all report `loaded`. No startup ERROR/CRITICAL entries
were found in the initial log check. No devices were actuated by verification.

## 6 December 2026

Staged upgrades on the Pi and NAS after reviewing upstream release notes:

| Service | Previous | Current |
| --- | --- | --- |
| Home Assistant | 2026.10.4 | 2026.12.0 |
| Music Assistant (local radio fixes retained) | 2.10.9 | 2.10.15 |
| Homepage | 2.7.0 | 2.9.1 |
| Zigbee2MQTT | 2.14.3 | 2.14.4 |
| AdGuard Home | 0.107.79 | 1.0.1 |
| Nginx Proxy Manager | 2.16.0 | 2.17.1 |
| Open WebUI | 0.12.5 | 0.13.5 |
| Uptime Kuma | 2.5.9 | 2.5.13 |
| ntfy | 2.37.1 | 2.38.3 |
| Frigate | 0.18.3 | 0.18.4 |
| Nest MediaMTX relay | 1.21.3 | 1.22.1 |
| Glances, Pi and NAS | 4.5.8-full | 4.5.10-full |
| Omada Controller | 6.3.0.111 | 6.3.0.112 |
| Wyoming Piper | 2.5.2 | 2.5.5 (immutable image digest) |
| RomM MariaDB | 11.4.13 | 11.4.14 |
| Camera-view nginx proxy | 1.29.8-alpine | 1.31.10-alpine |

The final infrastructure batch uses Glances 4.5.10, the supported v4 security
branch. Glances 5.0 changes the API schema and password format and is deliberately
deferred until Homepage compatibility is addressed. Both actual Homepage metrics
widgets return 200 with CPU, memory, temperature, uptime and filesystem data.
Piper retains `en_GB-alan-low`, its existing settings and model data; a Wyoming
test synthesized 66,560 bytes of audio without playing it on any device. RomM's
85 library records remain, the ROM table quick-check is OK, and the application
and database are healthy. Omada is healthy and all five known APs respond; no
AP firmware, Wi-Fi channels, or adoption settings were changed. The camera proxy
passed nginx config validation and was replaced without restarting Frigate.

Verified stopped backups for this batch: Pi
`omada-controller-20261206T211151Z`, `voice-piper-20261206T211337Z`; NAS
`romm-db-20261206T211330Z` (RomM stopped around the database backup).
Original stateless deployment copies are in Pi
`final-infrastructure-20261206.UR6fzK` and NAS
`final-infrastructure-20261206.Ha8MI9`, under the same private backups directory.

Separate follow-up: Pi Docker warns that memory/swap limits cannot be enforced.
The running kernel command line explicitly contains `cgroup_disable=memory`.
This boot setting was not changed as part of container maintenance; the separately
approved follow-up below subsequently enabled it and verified enforcement. Existing CPU
and thread limits were retained. Final frontend regression run: all 16 JS test
files pass; an obsolete inline-removal test was updated to assert the current
four queue actions, current-track protection, read-only mode and scroll retention.

### Pi memory-controller follow-up — completed 6 December 2026

`enable-pi-memory-cgroups.py` validates the single-line firmware command file,
preserves the existing boot arguments, backs it up to
`/boot/firmware/cmdline.txt.before-memory-cgroups`, and atomically appends
`cgroup_enable=memory`. Six regression tests cover preservation, idempotence,
ordering and invalid-input rejection. It requires sudo and never reboots by itself.
The user installed the change and rebooted; a repeated `--check` is a no-op.

The firmware can still prepend `cgroup_disable=memory` to `/proc/cmdline`; the
later explicit enable overrides it in Raspberry Pi's downstream kernel. Verify
the actual `/sys/fs/cgroup/cgroup.controllers` list, not just the presence of the
disable flag. After reboot it contains `memory`, and Docker reports no warnings.

Docker had discarded the unsupported limits when the old voice containers were
created. Recreated only Piper and Speech-to-Phrase from their existing Compose
configuration, preserving credentials and data. Kernel `memory.max` now reports
402653184 (384 MiB) and 1610612736 (1.5 GiB), respectively. No new memory limits
were imposed on other applications. Both voice services remain running without
OOM kills or restarts under these caps.

A disposable network-isolated 64 MiB container confirmed enforcement: allocating
96 MiB in a test child killed only that child, with `memory.events` recording an
OOM kill. The test container was removed afterward. Both Wyoming describe calls
passed; capped Piper synthesized 65,536 audio bytes without playing them. All Pi
containers recovered, no system services failed, DNS and main HTTPS URLs passed,
and the network boot recovery service completed successfully.

Rollback, if ever needed: restore only the saved boot command file with
`sudo cp /boot/firmware/cmdline.txt.before-memory-cgroups /boot/firmware/cmdline.txt`
and reboot. Do not restore unrelated system configuration. This reverts the boot
change, not the existing Compose voice limits.

All affected stateful applications received stopped, gzip/tar-verified backups
under `Maintenance/backups/<container>-20261206T...` on their respective host.
Each includes the original deployment file and image ID in `rollback.json`.
HA's backup is `homeassistant-20261206T204024Z`; MA's is
`music-assistant-20261206T204028Z`; the successful Frigate backup is
`frigate-20261206T204829Z`. The earlier Frigate `204458Z` and `204612Z` attempts
failed and are not verified rollback archives. No backups, images or volumes
were pruned. Restore matching old data and image together while stopped if a
database migration needs rolling back.

The backup helper now mounts only the requested persistent application-data
mounts rather than inheriting unrelated tmpfs/recording mounts. Frigate's stable
files were explicitly selected to avoid transient runtime marker changes.

Home Assistant config validation passed on a disposable writable copy before
deployment. Its official Hive library remains 1.0.10; no Hive image patch was
reintroduced. The existing HACS entry migrated to Marketplace, and registry
migrations completed. Music Assistant's two guarded radio patches were reviewed
against the new source, rebuilt, and passed ten tests. Scrypted's 0.147.0 local
IPC backport remains unchanged. RomM and Komodo were not upgraded again.

Verified: key HA integrations loaded (Hive, Hue, Sonos, MQTT, Frigate, MA,
ESPHome, Wyoming, Met and Marketplace); live Kitchen Show 8 homepage connected
with no error cards; heating/hot-water/weather available; HA database quick-check
OK; 161 Python configuration tests ran (159 passed, two dependency skips tested
separately inside HA); two actual Hive library tests and six focused queue/player JS test
files passed. The existing music history bridge reads recents, 13 queues and
Autoplay states, and Radio 4 resolves without starting audio. Actual audible
playback remains a user end-to-end check.

Private/public DNS resolution passed following AdGuard's upgrade. NPM's nginx
config and installed Cloudflare Certbot plugin validate; no forced certificate
renewal was requested. Main HTTPS endpoints return 200; all ten active Kuma
monitors are up. Open WebUI's database quick-check is OK, retaining one user and
45 chats. Six cameras process approximately 5 fps and have fresh recordings.

Ubuntu Desktop's four pending Snaps (Firefox, Firmware Updater, GNOME runtime,
Snap Store) were refreshed. No reboot is required; Steam Remote Play still
listens and Sunshine remains disabled. Snap reports an older, non-fatal
Snap Store warning about unknown `ubuntu-drivers-observe` interface (last seen
15 days before this maintenance); it was not introduced or broadly worked around.

## 2 November 2026 (historical)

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
