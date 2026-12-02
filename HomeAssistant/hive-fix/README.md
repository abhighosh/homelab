# Hive login-page compatibility backport

## Retirement during the 1 November 2026 upgrade

Production Compose now uses the official
`ghcr.io/home-assistant/home-assistant:2026.10.4` image. Its stock Hive manifest
already requires `pyhive-integration==1.0.10`, so the derived image and build
are no longer used. Keep these files and the old local image for rollback only.
The pre-upgrade configuration/database archive is under
`HomeAssistant/upgrade-backups/pre-2026.10.4-20261101/config.tar.gz` (private,
excluded from Git). Registry/database migrations mean a rollback must restore
that archive while HA is stopped, not simply select an older image. The
`rollback-2026.7.2.yaml` override selects the retained old image after restoration.

Verified after deployment: Hive, Sonos, Hue, MQTT, Frigate, Music Assistant,
ESPHome and Wyoming integrations loaded; heating/hot-water entities retained
their IDs and states; the Echo dashboard loaded all 14 views; recorder database
quick-check passed. Native Sonos entities remain hidden, not disabled. The
unreachable Echo warnings and the package `guest_wifi` customize warning were
not treated as upgrade failures; the Echo contrast task retries offline devices.

## Original backport

25 October 2026: Hive changed its public SSO bootstrap page from double-quoted
JavaScript assignments to single-quoted assignments with whitespace. The
installed `pyhive-integration==1.0.9` JSON reconstruction fails at character 19,
preventing integration setup/token renewal. Official patch release 1.0.10 fixes
the parser (Pyhass/Pyhive PR #170).

This derived image keeps Home Assistant 2026.7.2, installs only the official
1.0.10 wheel (hash pinned, no dependency changes), and updates the stock Hive
manifest's requirement so HA does not reinstall 1.0.9. Build context is only
this directory: no runtime data, tokens or credentials enter the image.
No custom integration, credentials, entity IDs or heating settings are changed.

Build/deploy from `HomeAssistant` using `docker compose build homeassistant`
and `docker compose up -d --no-deps homeassistant`. Existing config is mounted
as before. Hive may then need SMS reauthentication via its existing integration
entry; do not delete the entry or create a duplicate.

At the next planned HA upgrade, check the official Hive manifest. Once it pins
1.0.10 or another compatible fixed release, remove `build` and restore the
official image in `compose.yaml`. Do not carry this old base image forward
indefinitely. For rollback, restore the original official image and remove
`build`; the original library then returns, along with the known login failure.

References:
- https://github.com/Pyhass/Pyhive/pull/170
- https://github.com/home-assistant/core/issues/187516
