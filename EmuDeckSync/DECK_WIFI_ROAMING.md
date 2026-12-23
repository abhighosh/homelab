# Steam Deck home roaming policy

Prepared 17 November 2026 after five-minute Remote Play stalls correlated with
Deck ping loss, steady host/router performance and `simple:30:-65:300` in
NetworkManager logs. Pinning the current 6 GHz BSSID removed the periodic stalls.

Policy: `simple:30:-75:86400`. While signal is healthy, the periodic scan interval
is one day rather than five minutes. Below -75 dBm, the short interval is 30
seconds. This retains roaming but is not seamless and weak-signal scans can
still interrupt streaming. Threshold and movement behaviour require live tests.

The helper changes only the runtime wpa_supplicant `bgscan` property, with
read-back verification. It is scoped to the original home profile UUID and SSID.
It never reconnects, reads passwords, writes supplicant configuration, or edits
NetworkManager profiles. The pinned test profile is intentionally excluded.

Root-owned code lives in `/var/lib/deck-wifi-roaming`; systemd units are in
`/etc/systemd/system`. No read-only SteamOS image unlock or package installation
is needed. A 30-second oneshot timer reapplies the setting after reconnect/wake
if needed, without resetting the scan timer on every check. These persistent
locations are intended to withstand normal updates, not guaranteed against
resets or future API/backend changes. Errors leave ordinary Wi-Fi running.

## Update persistence repair — 16 December 2026

The SteamOS 3.9.8 update (build 20261208.2), installed on 14 December at
21:53 GMT, removed the timer. The installed Valve keep list explicitly retains
`/etc/systemd/system/*.service` and `*.wants/**` but **not `*.timer`**.
The update backup contains all three original files; after the update the
service and dangling enablement link survived, but the timer did not. The Deck
consequently returned to NetworkManager's `simple:30:-65:300` at connection time.
Our original expectation that the entire systemd configuration would survive
was incorrect; `/etc` is selectively migrated, not preserved wholesale.

`install-deck-wifi-roaming` now also installs
`/etc/atomic-update.conf.d/deck-wifi-roaming.conf` from the versioned
`deck-wifi-roaming-keep.conf`. It lists only the helper service, timer and
enablement link. Valve's own keep list preserves these custom `.conf` files,
so the rule itself carries forward. The Python helper remains in persistent
`/var/lib`. No OS image unlock, broad `/etc/**` exception or network-profile
change is necessary. The installer checks all inputs and validates both units
before enabling the timer. The runtime policy itself is unchanged.

Live repair: 16 December at 21:54 GMT. Service logged "Applied and verified
home roaming policy", and subsequent timer checks succeeded. Preservation
was checked against the device's actual updater rules; a future OS update
has not been performed as part of this repair. Factory resets and upstream
changes to the updater/interface still require review.

A second, independent Steam Link relay/loader problem was found during this
investigation; see [DECK_STEAMLINK_COMPAT.md](DECK_STEAMLINK_COMPAT.md).

Install from the staged directory using `sudo bash install-deck-wifi-roaming`.
Then activate the normal home profile:

```sh
sudo nmcli connection up uuid 9b046be2-874d-4136-ab26-148de79e9c25
sudo systemctl start deck-wifi-roaming.service
sudo python3 /var/lib/deck-wifi-roaming/deck-wifi-roaming.py
```

The profile activation interrupts the stream. Keep the pinned test profile
until stationary streaming, sleep/wake and room-to-room roaming are validated.

After SteamOS updates:

```sh
systemctl is-enabled deck-wifi-roaming.timer
systemctl list-timers deck-wifi-roaming.timer
sudo python3 /var/lib/deck-wifi-roaming/deck-wifi-roaming.py
```

Rollback (no reconnect normally required):

```sh
sudo systemctl disable --now deck-wifi-roaming.timer
sudo systemctl stop deck-wifi-roaming.service
sudo python3 /var/lib/deck-wifi-roaming/deck-wifi-roaming.py --restore
```

If runtime baseline is unavailable, reconnecting the normal profile restores
NetworkManager's defaults after the timer is stopped. The saved baseline is in
`/run`, contains no credentials, and is refreshed on each new default policy.

Do not switch to iwd without disabling this service; it targets wpa_supplicant.
No policy to force the Wi-Fi backend is installed.

Live installation: 17 November 2026, 21:54 GMT. Service logged "Applied and
verified home roaming policy" on the normal unpinned profile. `wpa_cli -s /run`
is necessary: a default /tmp reply socket is either read-only under service
hardening or invisible to the supplicant when PrivateTmp is enabled. All four
unit tests pass. Stationary streaming and physical roaming validation remain
pending; installation success alone does not establish those outcomes.
