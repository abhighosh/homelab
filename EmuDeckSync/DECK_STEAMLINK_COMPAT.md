# Steam Link local-streaming compatibility — 16 December 2026

## Evidence

Deck Steam Link Flatpak 1.3.32.316, app commit
`fddc9e0fb415b4461d9302d46a553abcc897ef8a67d1c0ddb3fad5faab8a35bc`,
Freedesktop runtime 25.08. The packaged `libsteamwebrtc.so` has a GNU_STACK
program header marked RWE. The newer loader rejects its executable-stack
request. The Deck log explicitly reports `ICE failed 3999` and
`cannot enable executable stack as shared object requires: Invalid argument`.

The 16 December 21:35–21:38 stream used `SDR->lhr->lhr`, despite both devices
being on the same home LAN. The last session averaged 71.85 ms ping, with
20.37% slow-network frames and network frame delays exceeding 600 ms; encoding
averaged 2.09 ms and decoding 0.69 ms. A 15 December direct-UDP session averaged
8.80 ms ping and 0.13% slow-network frames. Direct discovery/control connected
locally even for tonight's relayed video. Cached host addresses were correct
and the host firewall was inactive. Do not confuse a direct control connection
with a direct video transport.

The WebRTC loader failure explains why ICE is unavailable when Steam chooses
its P2P transport. It does **not** establish why this launch chose P2P rather
than yesterday's legacy direct UDP, nor prove the shared runtime was updated
on a particular date. This is independent of the lost Wi-Fi roaming timer.

Valve acknowledged the matching library problem in this
[Steam Link discussion](https://steamcommunity.com/app/353380/discussions/10/580552523733223466/).

## Private compatibility copy

`steamlink-library-compat.py` validates the ELF64 little-endian x86-64 shared
library and changes only the execute bit on its one GNU_STACK header, from
RWE to RW. It writes a **private copy**, never editing the Flatpak deployment
or OSTree hardlinks. The app-scoped user override is:

```text
LD_LIBRARY_PATH=/var/data/homelab-compat:/app/lib
```

Inside Flatpak `/var/data/homelab-compat` maps to
`~/.var/app/com.valvesoftware.SteamLink/data/homelab-compat`. Source and private
hashes are recorded there; no login tokens or pairing data are read. Other
Flatpak permissions and settings are unchanged. No global loader tunable or
executable-stack permission is enabled.

The helper and systemd user units live under the Deck user's home directory,
which is outside the selectively migrated `/etc` overlay. The user timer checks
every 30 seconds and at login. Unchanged source deployments take the stat-based
fast path. On an app update the copy is regenerated from the **new** library,
not reused from the old version. If upstream fixes the flag or removes the
library, the private override is retired and the app's packaged library path
restored. Unexpected ELF layouts fail visibly and remove the stale private
library instead of shadowing the new app with an old ABI. Custom pre-existing
library-path overrides are rejected rather than replaced.

There can be up to roughly 35 seconds between an app update and the next
scheduled check. Run the helper before immediately launching an updated app.
Restart an already-running Steam Link process after applying the fix; changing
the launch environment cannot repair a process already running. No game or
Steam desktop restart is required. A future upstream packaging/API change can
still require maintenance; this is not a promise of universal update survival.

## Install and check

As `deck`, without sudo, from the staged directory containing all three files
and the installer:

```sh
bash install-steamlink-library-compat
systemctl --user status steamlink-library-compat.timer
python3 ~/.local/share/homelab/steamlink-library-compat.py
```

Verified in the actual Flatpak runtime with a separate linker namespace
(`dlmopen`, matching the app's failure): the packaged library fails with the
original executable-stack error, while the private library loads successfully.
Both files were checked: original remains RWE and private copy is RW.
Seven compatibility tests pass, including version refresh, upstream fix/removal
retirement, malformed input and minimal one-byte modification. Five roaming
tests pass. User timer is enabled and its service exits successfully.

Live reconnect at 21:57 GMT used direct UDP to `192.168.0.180:27031`, with no
relay. The resulting short-session summary averaged 6.22 ms ping, 0% slow-network
frames, 1.33 ms encode, 4.37 ms network frame time and 59.92 FPS. This verifies
the current LAN route, not sustained performance across every future launch.
Legacy direct UDP does not exercise ICE, so the successful linker test remains
the separate verification of the private library. A longer playing session and
the next real OS/app update remain the final persistence/performance tests.

## Rollback

Quit Steam Link, then as `deck`:

```sh
systemctl --user disable --now steamlink-library-compat.timer
systemctl --user stop steamlink-library-compat.service
python3 ~/.local/share/homelab/steamlink-library-compat.py --restore
```

This removes only the private library/state and restores the packaged app's
effective library path. Installed user units remain available for a later
re-enable. Pairings, streaming preferences and the packaged application are
unchanged.
