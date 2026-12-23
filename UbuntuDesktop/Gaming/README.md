# Gaming session

Host-level configuration for the restricted `gaming` account on
`ubuntu-desktop`.

The account is deliberately separate from the administrative `abhi` account.
It must not receive sudo, Docker access, development credentials, or access to
`/home/abhi`.

The host uses native GNOME Wayland and starts Steam in Big Picture mode when
`gaming` logs in. Steam and Big Picture preferences, controller layouts, login
tokens, and other per-user runtime state remain on the host and do not belong
in this repository.

## Steam Deck display switching — 23 December 2026

Installed only for gaming. The GNOME Shell drop-in adds a native, persistent
MetaVirtualMonitor (serial 0x00, 1280×800 at 90 Hz). Do not substitute a
RecordVirtual/vmon stream: disabling its output crashed Mutter 50.1 in testing.
Steam's service pulls in the watcher and briefly selects the Deck display before
Steam starts for remembered PipeWire capture. On a local start expect a short
TV blank while Steam obtains permission (about 8 seconds of idle time). The
watcher never approves a portal dialog. If the display is unavailable, the
optional pre-start command must not prevent Steam from starting.

The watcher follows Steam's remote_connections.txt for an accepted request
matching the Deck ID, not its IP. Keep the device ID in the gaming account's
private ~/.config/steam-deck-display.id (mode 600, not in Git). For a new
pairing, match the “Received streaming request” entry to a known Deck session
before updating this file and restarting the watcher while idle.

After a request, both game and streaming audio must be absent for at least
30 seconds before TV recovery. Failed checks defer recovery. A sleeping S90F
can expose only 4K60 after resume; the watcher prefers 119.88 Hz VRR, uses an
available 4K HDR mode otherwise and checks for 120 Hz again while idle. All
layout changes are temporary. No changes to monitors.xml or game settings.

To reinstall, stage steam-deck-display, steam-deck-display.service,
steam-deck-start.conf, steam-deck-shell.conf and setup-steam-deck-display
together and run `sh setup-steam-deck-display` as gaming, after Steam autostart
and the sleep guard are installed. Log out and back in when idle. Inspect
`journalctl --user -u steam-deck-display -b`. Run
`~/.local/bin/steam-deck-display verify` to check both modes without applying
them, or use `tv` for manual idle recovery. To roll back when idle, stop the
watcher, restore TV mode, rename only the two 91-deck-display.conf drop-ins
under app-steam.service.d and org.gnome.Shell@ubuntu.service.d to .disabled,
reload the user manager and log out/in. Never restart GNOME during gameplay.

## Steam Link reliability — 19 December 2026

A failed connection had two separate errors: the Deck rejected an expired Steam
networking certificate, then connected directly over LAN but the host fell back
to X11 capture because the native ScreenCast display selection needed approval.
The Deck's roaming and private Steam Link library repairs were still active.
Restarting Steam refreshed its networking state. The normal GNOME Share Screen
dialog was approved with Remember checked; native PipeWire capture permission
then survived another Steam restart. During an actual stream the host negotiated
PipeWire capture and NVENC HEVC. A dormant PipeWire video node while idle is
normal: Steam explicitly releases capture until streaming begins.

`setup-steam-autostart` now installs a persistent **user** `app-steam.service`,
with the same application identity used for that successful consent test.
GNOME's autostart imports the current display environment through
`steam-session-start`; menu/URI launches retain Extest and `-pipewire`.
`setup-console-session` reuses this installer rather than overwriting it.

`steam-sleep-session.service` uses systemd's documented sleep.target pre/post
pattern, not a hook that tries talking to a frozen user manager. Before sleep,
it stops only the managed, idle Steam session; after wake, it waits up to 15
seconds for network readiness and restores only that session. A game runtime,
nonzero game environment, Steam streaming audio sink (even silent), unreadable
status, or unmanaged client prevents refresh. A deliberately closed Steam client
is not reopened. There is no forced kill, scheduled mid-game restart, portal
permission reset, certificate-validation bypass, or automatic permission click.
This reduces stale long-lived client state; the exact upstream reason for the
certificate's failure to refresh is not proven.

Install on the host with `sudo ./setup-steam-autostart`. It does not restart
current Steam or a stream. Read-only guard check, as gaming with its runtime/bus:
`/usr/local/libexec/steam-sleep-session check`. Lifecycle messages are available
with `journalctl -u steam-sleep-session.service`; Steam startup with
`journalctl --user -u app-steam.service`. Regression tests:
`python3 -m unittest discover -s UbuntuDesktop/Gaming -p 'test_steam*.py'`.
Disable automatic idle refresh with
`sudo systemctl disable steam-sleep-session.service` (without `--now`).

Live validation at 22:45 GMT: idle Steam stopped before suspend at 22:45:09,
Wake-on-LAN resumed the machine at 22:45:17 (before the fallback RTC alarm),
the permanent Steam unit started automatically, and remembered ScreenCast
permission restored at 22:45:22 without a dialog. The resume marker was cleared
and the fallback alarm disarmed. The first migration trial exposed systemd's
cached transient-unit definition; the resume helper now reloads unit definitions
before starting. Protected desktop helper environments outside Steam's cgroup
are not false game alarms; unreadable tasks inside it still block refresh.
The 23 December permanent-service test verified automatic PipeWire capture at
1280×800 after both reboot and suspend/resume. The first disconnect restored
the Samsung at 119.88 Hz with HDR and VRR after 33 seconds of idle time.

## Cemu TV input and launcher cleanup — 3 November 2026

The gaming account uses native Cemu with `Wii U Pro Controller` as player one.
Its saved `TV-Pro` profile uses Steam Input's virtual controller and preserves
the existing button mappings. The native physical receiver identity differs
from the identity visible inside Steam's launch environment; mapping only the
physical 8BitDo device caused in-game input to stop. `TV-Physical` retains that
physical mapping for direct launches outside Steam. Set
`autoMapCemu=false` in `~/.config/EmuDeck/settings.sh` (also reached through
`~/emudeck/settings.sh`) so EmuDeck does not overwrite manual Cemu input settings.
Its mapper currently reports `touchscreen=True gamepad_mode=True` on this desktop
with one receiver connected, selecting a Wii U GamePad template at every launch.
Other emulators' automatic mapping is unchanged. Existing Deck and GamePad
profiles remain available for manual selection; a different input device may
need a different profile when Cemu AutoMap is disabled. Games requiring Wii U
GamePad features can still select an appropriate profile in Cemu.

Do not keep `.desktop` backups anywhere inside `~/.local/share/applications`:
GNOME/GIO indexes subdirectories too, including this setup's hidden backup
directory. The 18 old launchers from `.pre-ubuntu26-launcher-fix-20260913` were
moved to `~/.local/share/emudeck-backups/launcher-fix-20260913`. The optional
`Cemu (Proton).desktop` has `NoDisplay=true`, leaving the native Cemu menu item
visible without removing the Proton installation or changing Steam shortcuts.
Prior settings are backed up under
`~/.local/share/emudeck-backups/cemu-desktop-fix-20261103`.

Verified the EmuDeck `Cemu_setControllers` hook leaves the native player-one
profile unchanged and GIO exposes one visible Cemu entry with no old backup
launchers. While Twilight Princess ran, read-only controller detection using
its actual Steam environment reported UUID
`0_030079f6de280000ff11000001000000`, unlike the physical receiver seen from SSH.
The corrected `controller0.xml` and `TV-Pro.xml` use that observed Steam identity.
In-game TV input still needs a user test. No ROM, key, save, Steam shortcut or
other device's settings changed.

## Eden two-player TV setup — 3 November 2026

Two paired 8BitDo USB receivers are detected independently by Ubuntu and Steam.
Eden's existing Steam Input mappings use the virtual gamepad GUID
`03000000de280000ff11000001000000` with ports 0 and 1 for players one and two.
Player two had mappings but `player_1_connected=false`; it is now explicitly
enabled (`player_1_connected=true`, `player_1_connected\default=false`). Unused
players three through eight are disconnected, removing pre-existing phantom
connected slots. Player one's settings and all button/axis mappings are unchanged.
The per-game configs had no player-profile overrides. Changes are local to
`gaming`'s `~/.config/eden/qt-config.ini`, not synced to other clients. Backup:
`~/.local/share/emudeck-backups/eden-player2-20261103/qt-config.ini`.

Verify with both controllers on and a multiplayer game launched **through
Steam**: the actual Steam virtual-controller environment differs from plain SSH
or direct application launches. Configuration validation passed; in-game input
still needs a two-player test. Steam's controller order determines player order.

## Controller desktop input on Wayland

9 November 2026: a manual Applications-menu launch bypassed Extest because
`~/.local/share/applications/steam.desktop` linked to Steam's unwrapped
`deb-installer/steam.desktop`. The running client had no Extest mapping and
inherited `DRI_PRIME=pci-0000_06_00_0` plus
`VK_LOADER_DRIVERS_SELECT=*intel*`: GNOME's non-default GPU on this machine
is the Arc, not the display-driving RTX 3080. A per-user desktop override now
routes all Steam menu actions and URL launches through `steam-extest`, retains
`-pipewire`, and disables the two non-default-GPU desktop hints. The original
launcher/link is preserved in `~/.local/share/emudeck-backups/steam-extest-launcher-*`.
`setup-steam-launchers.py` reapplies this idempotently as `gaming` and is also
called by `setup-steam-autostart`. Do not modify Steam's generated source
launcher or preload Extest globally. If Steam later replaces the per-user
override, rerun the helper; the wrapper cannot affect an already-running client
that was started through a different route.

Steam's desktop controller layout requests GNOME's Remote Desktop portal when
it injects mouse or keyboard input under Wayland. Current Steam clients do not
reliably preserve that permission when the controller reconnects.

`install-extest` installs a pinned build of
[Extest](https://github.com/Supreeeme/extest), a small XTEST compatibility
library that translates Steam's synthetic desktop input into a Linux `uinput`
device. The library is preloaded only into Steam through
`/usr/local/bin/steam-extest`; it is not a daemon and it is not globally
preloaded.

Run on `ubuntu-desktop`:

```console
sudo ./install-extest
```

The installer verifies the source archive checksum, builds the 32-bit library,
records its pinned upstream revision under `/usr/local/share/doc/extest`, and
installs the GNOME autostart entry. Ubuntu grants `/dev/uinput` access to the
active local session through a device ACL, so the `gaming` account does not
need permanent membership of the `input` group.

To disable Extest without uninstalling anything, change the autostart command
back to `/usr/games/steam -gamepadui`. To remove it, delete
`/usr/local/bin/steam-extest`, `/usr/local/lib/extest`, and
`/usr/local/share/doc/extest`, then rerun `setup-steam-autostart` after changing
its command.

## Console wake

Home Assistant's Remote Access page and the Echo equipment pane share
`HomeAssistant/dashboards/ubuntu-desktop-controls.yaml`. Requests use the single
`script.ubuntu_desktop_power` handler from `packages/ubuntu_desktop_wake.yaml`.
The status tile shows an animated Waking/Sleeping indicator, and both actions
are replaced by dimmed, non-interactive tiles until the request finishes.
Icon taps use the same confirmation/action as tile taps. Server-side single
mode also prevents conflicting calls from another dashboard/client.

The handler confirms LAN reachability through the existing WOL switch, refreshing
only during a request, with a 90-second deadline (an in-flight network probe can
finish slightly later). A timeout reports failure and permits retry; it does not
send an opposite action. Offline is labelled “Asleep / offline”, since ping
cannot distinguish suspend from shutdown or network loss. Awake means network
reachable, not that Steam/Tailscale/SSH startup has completed. No background
polling service, reboot, or firmware setting is added. Reload HA input_text,
script and template integrations after deploying; no HA restart is needed.

`setup-console-wake` configures two independent wake paths and controller
recovery after resume:

- magic-packet Wake-on-LAN on `enp10s0` through native Netplan and
  NetworkManager settings;
- wake from the 8BitDo receiver below USB root hub `usb3`, using a narrow udev
  rule;
- a post-resume re-probe of USB device `3-1` when it matches the active 8BitDo
  receiver (`2dc8:3106`). Steam can otherwise miss the receiver because it
  changes from its idle identity while the graphical session is still
  resuming.

Run on `ubuntu-desktop`:

```console
sudo ./setup-console-wake
```

The Ethernet MAC address is `c8:7f:54:68:05:15`. The machine uses deep (S3)
suspend. Both controller wake and Wake-on-LAN should be tested after firmware,
kernel, or motherboard configuration changes. The re-probe waits three seconds
for resume to settle and does nothing if the controller is off or the expected
receiver is not present.

## Console session

The `gaming` account has no interactive password and is dedicated to the TV.
It must therefore never lock: a lock screen would make the console unusable
and inhibit Wayland capture. GNOME's blank-only state also prevents a new XDG
Portal capture session, so `setup-console-session` disables locking and uses
matching 15-minute idle and suspend thresholds. This preserves idle detection
while avoiding a prolonged blank-only interval before the machine suspends:

```console
sudo ./setup-console-session gaming
```

Sunshine's application hooks inhibit sleep throughout an active stream. Local
input keeps the GNOME session active during normal console use.

## Sunshine on native Wayland

Sunshine is installed as the system Flatpak. GNOME Wayland capture uses the
native XDG Desktop Portal and PipeWire path. The first launch requires choosing
the Samsung display and allowing remote interaction; GNOME stores the resulting
portal restore token in Sunshine's per-user state.

`setup-sunshine-host` installs the input rules, loads `uhid`, and enables the
vendor-provided service for the graphical session:

```console
sudo ./setup-sunshine-host gaming
```

Do not restore the old X11/NvFBC capture settings. The service starts only once
the graphical session exists, so the portal and the physical Wayland display
are available. Pairing credentials, certificates, restore tokens, and the
mutable Sunshine configuration are deliberately not stored in Git.

### Stream colour and suspend handling

22 November 2026: RTX 3080 / NVIDIA open 615.71.09 hit a resume-time
`NV_ERR_STATE_IN_USE` allocation failure in `kernel_graphics.c:2479`, followed
by a non-terminating `alloc_free.c:360` / `rs_server.c:1382` assertion loop.
That blocked process-list readers (including Codex SSH startup), left suspend
unfinished and prevented an ordinary reboot. Evidence is saved on the desktop
at `/var/tmp/resume-failure-20261122.log`. The signature matches NVIDIA upstream
issue [1497](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1497).

`setup-suspend-session-freeze` installs a persistent systemd suspend override
which restores `SYSTEMD_SLEEP_FREEZE_USER_SESSIONS=true`. It requires an active
Wayland session and `UseKernelSuspendNotifiers: 1`; it must not be applied
blindly to the older Xorg/VT-switch sleep path. The late `zz-` filename overrides
the existing NVIDIA `nvidia-suspend-nofreeze.conf` without editing that file.
This keeps user applications frozen until kernel-managed GPU recovery finishes,
reducing the opportunity for concurrent GPU access. It is a mitigation, not an
upstream driver fix or proof that every resume failure is eliminated. No driver,
HDR/VRR, kernel-module, or idle-sleep setting is changed.

Verified on the same boot with two consecutive RTC-woken suspend cycles at
09:49 and 09:50 UTC: each logged a successful user.slice freeze/thaw, completed
the suspend service, retained a responsive RTX 3080 and Codex control socket,
and left no blocked processes or new NVIDIA assertion/Xid errors. The temporary
RTC alarm was disabled afterward. Long overnight sleep still needs observation.

Install using `sudo bash setup-suspend-session-freeze` with its companion `.conf`
in the same directory. Roll back by removing only
`/etc/systemd/system/systemd-suspend.service.d/zz-console-freeze-sessions.conf`
and running `sudo systemctl daemon-reload`.

Sunshine's Linux HDR support does not cover NVIDIA NVENC with GNOME's XDG
Desktop Portal. Capturing the HDR desktop into an SDR stream produces washed
out colours. Both Sunshine applications therefore call
`sunshine-stream-prepare` before streaming and `sunshine-stream-restore` after
disconnecting. The hooks temporarily select GNOME's `sdr-native` colour mode,
retain 3840x2160 at 119.88 Hz with VRR and 200% scale, and restore `bt2100`
afterward.

The prepare hook also creates a systemd sleep inhibitor for the duration of
the stream. The restore hook releases it even if the TV has disconnected and
HDR restoration fails. This allows normal idle suspension after streaming
without risking suspension during a quiet game or cutscene.

### Remote Steam launches and saved capture consent

When launching Steam over SSH, use the gaming user's session environment and
`systemd-run --user --collect --unit=app-steam /usr/local/bin/steam-extest -pipewire -gamepadui`.
Do not use arbitrarily named transient services (such as a controller-test
service) or run the launcher directly in an SSH scope: the desktop portal may
not identify these as `steam`, so its existing Steam-only screen-capture restore
token cannot be reused. Ensure Steam is closed and no game is running first.
The existing `steam.desktop` GNOME autostart remains unchanged.

Verified 14 November 2026: the proper `app-steam.service` launch immediately
logged “Finished obtaining persistent permissions” without new consent, whereas
the arbitrary service and SSH-scope launches waited at screen selection.
No portal bypass, extra permissions, token reset or PipeWire disabling needed.

15 November 2026: the running Steam client is now ELF64 (`steamrt64/steam`).
The original ELF32 Extest preload was rejected with `ELFCLASS32`, leaving
XTEST input to trigger remote-control consent again. `install-extest` now
builds both architectures from the same pinned upstream source; `steam-extest`
selects the 64-bit library when the 64-bit client is installed. This requires
a full Steam restart to activate. Screen-capture permission remains separate
and must not be disabled or reset to address an input-only prompt.

### Fullscreen capture reliability

Some fullscreen Vulkan applications, notably Eden, can enter GNOME direct
scanout. The TV continues to update, but portal-based streaming may receive a
stale composited frame. `setup-stream-compositor-guard` installs a minimal
GNOME Shell extension that disables direct scanout only while streaming:

```console
sudo ./setup-stream-compositor-guard gaming
```

For Sunshine, its existing application hooks update the guard when the stream
inhibitor starts and stops. For Steam Remote Play, an event-driven user service
watches for Steam's `steam-streaming-playback` PipeWire/Pulse sink. It enables
the guard when the sink appears and disables it after the session ends. There
is no polling, and direct scanout remains available for local gaming.

### Stable TV identity for headless streaming

The Samsung S90F exposes a reduced fallback EDID while it is asleep. That EDID
identifies the display only as `SAMSUNG` and omits the normal 4K/120 Hz modes,
whereas GNOME's ScreenCast portal has authorised the powered-on `S90F` display.
Steam Remote Play consequently fails with `no target node available`, then its
X11 fallback cannot capture the native Wayland desktop.

`setup-stable-tv-edid` installs the checksum-verified 256-byte EDID captured
from this S90F and supplies it to DRM through the supported
`drm.edid_firmware` kernel option. The only normalization changes the HDMI
Forum extension override from three extension blocks to the one block NVIDIA
actually exposes, then repairs that block's checksum. Without this correction,
the firmware loader rejects the otherwise identical capture because its
declared and allocated sizes differ.

```console
sudo ./setup-stable-tv-edid install
sudo reboot
```

The physical HDMI connector is not forcibly enabled, preserving the real
connector path and its HDR/VRR capabilities. After installation, verify the
S90F identity and 3840x2160 at 119.88 Hz with the TV both on and asleep. Also
test VRR, HDR, Steam Remote Play, and Sunshine after a graphics-driver update.

Rollback is fully reversible:

```console
sudo ./setup-stable-tv-edid remove
sudo reboot
```
