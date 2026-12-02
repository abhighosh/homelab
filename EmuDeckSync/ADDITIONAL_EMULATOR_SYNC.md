# Isolated emulator saves and profiles

Configured 2026-11-10. The application and game names are deliberately omitted.

The new setup is independent of the original Eden folders. Launch on Ubuntu
Desktop through `~/.local/bin/additional-emulator` or the updated Steam shortcut,
not by opening the AppImage directly (which bypasses configuration isolation).
The original Steam shortcut now uses the confirmed Windows/Proton 11 setup below.
A separate `(Native)` Steam shortcut and the `additional-emulator` Applications
launcher remain available for native AppImage use.

## Confirmed working configuration — 11 November 2026

This section supersedes the historical trial notes below. The user confirmed a
major performance improvement after switching the repaired Windows executable
from Proton 10 to Proton 11. The saved Steam compatibility mapping is `proton_11`
for shortcut `3253940495`; it persists across Steam restarts.

- Active prefix: `/home/gaming/Emulation/storage/additional-emulator/proton-prefix-11-fastmem`.
  The trial-derived directory name is intentionally retained; no rename or further
  prefix migration is needed to make this permanent.
- Executable remains the separately prepared `proton-layout-trial.exe` described
  below. Keep the load-address repair and matching DLSS plugins when updating.
- Proton 10's installed `kernelbase.dll` lacks `CreateFileMapping2`. The application
  reported failure to initialize its fast-memory implementation. Proton 11 exports
  that function; the missing-function and fast-memory initialization errors are
  absent in the new startup log, and DLSS remains available through Streamline.
- Diagnostic `PROTON_LOG`/`PROTON_LOG_DIR` flags are absent. The running process has
  `WINEDEBUG=-all`; no profiling or debugger is needed for normal play.
- Native Steam shortcut `3564929523`, its artwork and user-managed collection
  membership are unchanged. Both variants continue using the isolated shared saves.
- Retain `proton-prefix-10` and the timestamped
  `~/.local/share/emudeck-backups/proton11-fastmem-*` backup for rollback.
  To roll back, fully exit the emulator and Steam, change only the Windows entry's
  compatibility mapping to `proton_10` and its `STEAM_COMPAT_DATA_PATH` to the old
  prefix. Do not restore old saves or overwrite the entire shortcuts database.

The original setup script is a one-time provisioning tool, not an updater: do not
rerun it against this working installation. Never run both variants simultaneously
against the shared saves.

### Confirmed periodic-stutter fix — 11 November 2026

After the Proton 11 improvement, the user reported stutters every ten seconds.
Live application logs showed 421–429 ms presentation hitches roughly every 10.4
seconds, coinciding with 416–432 ms memory walks and a busy `MemoryProbe` thread.
These hitches had negligible compilation work and no major page faults; GPU clocks
remained stable while GPU utilisation dropped.

The Windows shortcut now adds `EDEN_NX2_MEM_OWNERS=0` before `%command%`.
Inspection of this build's code confirmed that the memory-owner diagnostic is on
by default and a value starting with `0` skips its thread creation. This does not
disable fastmem, DLSS, zero-page trimming, or change the executable. Other shortcut
settings and the native entry are unchanged. Runtime verification confirmed the
setting was inherited and the `MemoryProbe` thread was absent. The user confirmed
gameplay was much better and requested retaining this fix for future updates.

For future application updates:

1. Preserve `EDEN_NX2_MEM_OWNERS=0` in the Windows Steam shortcut. Replacing the
   application files alone should not remove this shortcut-level setting; reapply
   it if the shortcut is recreated.
2. Keep Proton 11 (or a verified compatible successor), the isolated prefix and
   shared-save configuration. Follow the executable preparation and matching DLSS
   plugin instructions below where still required by the new build.
3. Verify that the updated build still honours the diagnostic setting and that
   `MemoryProbe` is absent during gameplay. Do not assume an undocumented control
   remains effective across versions; if it changes, investigate the new build.
4. Check DLSS initialization and test gameplay for at least a minute to catch any
   recurrence of the ten-second stalls. Preserve the prior working build for rollback.

A shortcut backup is under `~/.local/share/emudeck-backups/memory-probe-off-*`.
To reverse, close the game and Steam and remove just `EDEN_NX2_MEM_OWNERS=0` from
this Windows shortcut's launch options; do not restore unrelated shortcut entries.

### Updated Windows release — 11 November 2026, 00:40 GMT

Installed the new ZIP from the gaming user's Downloads, staged separately before
activation. Archive SHA256:
`f373a6033f2cb3b57f408d9005c11d8d49d58c445229ec1227788f9fba777e6b`.
Regenerated `proton-layout-trial.exe` from the new original (79,717 DIR64
relocations); original retained unmodified alongside the prepared copy. The five
executable-preparation regression tests pass.

Rollback application, portable configuration, Steam configuration and checksummed
manifest are retained in:
`/home/gaming/.local/share/emudeck-backups/application-update-20261111T003854Z`.
The previous application is the `previous-application` subdirectory. Roll back only
with the application closed; preserve the current shared saves.

The new release contains a changed AppData selection mechanism, but the existing
`user` symlink continues to select our portable data. Verified the running process's
log is in the existing `proton-data` directory, with the NAND, SD card, mod and key
links unchanged. No data migration was performed. Steam shortcut, native entry,
Proton 11 prefix, and `EDEN_NX2_MEM_OWNERS=0` remain unchanged.

Runtime checks: DLSS available through Streamline; no missing CreateFileMapping2
or fastmem initialization failure; no `MemoryProbe` thread and no memory-walk
hitches in the observed log. Existing NVIDIA updater/optional latency-library
errors remain; they do not prevent the reported successful DLSS initialization.
The user confirmed gameplay looked fine after this update.

### Presentation and final performance pass — 11 November 2026

The user manually disabled V-sync in the application's On/Off UI and reported a
further improvement. The running Windows log confirms `Immediate` presentation,
with global `use_vsync=0`; DLSS remains enabled. Do not reapply the proposed Mailbox
test: its guarded script made no change because the application was running.

Read-only checks with V-sync off: Proton 11 active, fastmem initialization healthy,
memory-owner probe disabled, Wine debug logging off, fsync enabled, asynchronous
GPU/shader options and multicore enabled. GPU approximately 40% utilised at 1950 MHz,
55 C, with no thermal or power-cap throttling flags. About 9 GiB available RAM;
no active swap-in/out in the sampled intervals and no major process page faults.
Recent logged hitches were around 50–60 ms with GPU drain waits and host memory
protection work, not the former 420 ms periodic memory walks.

Twenty-second samples (not a controlled frame-rate benchmark): native 121.75 CPU
seconds and 427,625 context switches; Proton/FIFO 108.57 CPU seconds and 1,223,203
switches; Proton/Immediate 99.87 CPU seconds and 1,034,224 switches. Different scenes,
rendering paths and elapsed gameplay can affect these numbers; they do not prove
a causal improvement or a precise native/Proton performance ratio. CPU effective
sample frequency was about 4.1 GHz on Proton; policy is `balance_performance`.
No further performance or global power-policy changes were applied.

## Shares

| Syncthing folder ID | Relative path below the private NAND |
| --- | --- |
| `additional-emulator-saves` | `user/save` |
| `additional-emulator-profiles` | `system/save/8000000000000010/su/avators` |

Private NAND roots:

- Desktop: `/home/gaming/Emulation/storage/additional-emulator/nand`
- NAS SSD: `/srv/emulation/storage/additional-emulator/nand`

Both shares are send-and-receive, with filesystem watching, ignored permissions,
and staggered versioning (one-year maximum age). Ten conflict copies are allowed.
Only Desktop, NAS, and Windows are included; neither Brick nor Steam Deck is shared.
The NAS offers these folders to Windows; accepting and choosing Windows paths is
a separate manual step. No Windows paths or emulator settings have been changed.

Initial verification: 22 save files (including system save data) and one profile
database matched by checksums on Desktop and NAS. Both folders idle, zero pending
items and zero errors. Existing Syncthing folder configurations unchanged.

## Windows handoff

1. Close the emulator before changing paths or importing profiles. Back up its
   existing save and profile directories first; retain any newer Windows saves.
2. Use a **separate** private NAND/data setup, not the original Eden directory.
3. Accept the two NAS folder offers in local Syncthing (`http://127.0.0.1:8384`),
   selecting the corresponding subdirectories within that private NAND. Do not
   accept an overwrite/revert operation without comparing any existing saves.
4. Configure the emulator to use that NAND and the matching save-data base.
   The save-data base is the NAND root, not the `user/save` leaf directory.
5. Select the restored `Player` profile (save-owner prefix `DA60`), then verify
   the expected save appears before playing. Application configuration, keys,
   firmware, installed content and mods are not part of these two shares.

Close the emulator and wait for sync to finish before moving between machines.
Do not run the same save on two machines simultaneously. Version history helps
recover remote replacements but is not a substitute for a separate backup.

### Windows repair and verification — 10 November 2026

Windows uses a `user` directory junction beside the additional application's
executable, targeting `D:\Emulation\storage\additional-emulator`. Its keys,
firmware and installed contents were copied locally, not added to these shares.
The private Qt configuration keeps the Windows input mappings, with NAND and
save-data base set to `D:/Emulation/storage/additional-emulator/nand` and the
DA60 profile in slot 1 selected explicitly (default flags false).

The initial Windows profile share contained a transcription error:
`800000000000001-` instead of `8000000000000010`. Syncthing was successfully
syncing into the wrong directory while the emulator generated a new profile in
the correct directory. The incorrect folder remains on disk but is no longer
shared or used. No save directory was removed or moved.

Via authenticated Windows SSH, the correct synced profile database and the
generated local profile/configuration were backed up in
`C:\Users\abhis\AppData\Local\EmulationBackups\additional-emulator-20261110T205630Z`.
The profile share was paused, its path corrected through Syncthing's config API,
the good profile database copied into place, the private settings corrected,
and the share resumed/rescanned. The profile SHA256 matches NAS; both Windows
shares are idle with zero errors and 100% completion reported by NAS. The user
subsequently confirmed the emulator works after this repair.

Follow-up audit confirmed NAS `emudeck-roms` is send-only from
`/srv/emulation/roms`, with Windows receive-only at `D:\Emulation\roms`.
Both indices contain 59,019 files / 146,536,482,073 bytes, with Windows completion
100%, no needed items/errors and no receive-only local changes. Windows was
performing a routine scan at the time of inspection. All 22 private save files
and the single profile database were additionally compared by aggregate SHA256
over relative filenames and individual file hashes: Windows and NAS match.

Windows SSH: `abhis@192.168.0.87`, dedicated Pi key
`~/.ssh/id_ed25519_windows_gaming`. The user verified the ED25519 host fingerprint
`SHA256:BjVyRAmbW3lEnkrvHnUcOL22gLIxATCthpE+Or6yvTU` locally. The standard
OpenSSH firewall rule permits only `192.168.0.220`, across all network profiles
(its prior Private-only scope prevented connection). No port forwarding or
internet exposure was added. Do not log process names/arguments or application
and ROM filenames while diagnosing this private setup.

## Provisioning and rollback

### Windows build through Proton on Ubuntu — 10 November 2026

The working Windows application directory was copied without its `user` data
into `/home/gaming/Applications/additional-emulator-windows`. The original
executable basename is intentionally omitted. Its `user` symlink points to
`/home/gaming/Emulation/storage/additional-emulator/proton-data`, with separate
Windows Qt settings and shader/cache storage. Its NAND, keys, SDMC, mods and dump
locations link to the existing private data. Saves/profiles therefore remain in
the original two Syncthing shares; no new NAS folder or sync root is introduced.
Windows settings were copied and adjusted to `Z:/home/gaming/...` paths, retaining
the Windows input mappings and selected DA60 slot. Linux shader caches are not
copied into the Wine profile. Only saves/profiles are shared between computers.

The existing game shortcut keeps its app ID and title. Its target is now the
Windows executable, with Steam compatibility mapping `proton_11` (installed
Proton 11.0). Launch options clear the former GPU overrides and native Qt platform
override, disable Proton's optional Wayland path (`PROTON_ENABLE_WAYLAND=0`),
and set `STEAM_COMPAT_DATA_PATH` to the private `proton-prefix` below the same
storage base. The ROM argument is translated to its `Z:` path. `%command%` must
remain unquoted so Steam can expand its compatibility command. This keeps Steam
Input associated with an XWayland game window, not the desktop layout.

The original AppImage and native launcher remain untouched. Backups of the
shortcuts, global Steam config, native launcher, saves and profiles are in
`/home/gaming/.local/share/emudeck-backups/additional-emulator-proton-20261110T212015Z`.
An earlier stopped preparation also produced a backup directory, before the
application copy completed; prefer the timestamp above for this transition.

Static verification confirmed the Windows target exists, portable NAND resolves
to the existing synced NAND, the profile selection is retained and Steam loads
the compatibility mapping. Ten native/Proton setup unit tests pass. Steam was
reopened through the existing Extest/Big Picture/PipeWire launcher under a
transient desktop user service so it survives SSH disconnection. First launch,
graphics, save loading and Steam Input still require an interactive game test;
this is not yet a verified performance or compatibility improvement.

#### Failed launch investigation

The first Steam launch failed before the executable started because the custom
prefix directory itself did not exist (`pfx.lock` FileNotFoundError). The helper
now creates it before handoff. After this fix Proton initialized and the Windows
application read the ROM and portable configuration, but exited during JIT setup
before Vulkan initialization. Private Proton diagnostics contain a C++ exception
whose type is `Xbyak::Error`. No kernel OOM event was seen and substantial RAM was
available. This does not establish the precise JIT failure or prove that no
Windows build can work with Proton.

A controlled trial with installed Proton 10.0-4 and a fresh `proton-prefix-10`
reproduced that exception. The live shortcut is currently on `proton_10` with that
separate prefix. An isolated `vtable_bouncing=false` configuration test did not
resolve it and was reverted. Verbose logging was disabled afterward; diagnostic
logs and both prefixes remain for review. The native launcher and all save shares
remain untouched. This unmodified Windows build was not working under either
tested Proton version. The subsequent load-address trial below now reaches
graphics initialization; interactive input validation is still pending.

#### Confirmed JIT range failure and separate load-address repair

A bounded GDB trace captured Xbyak error **16**, `offset is too big`. The failed
generated `call rel32` tried to reach `0x1403bc460` from `0x801f015f`: a positive
displacement of `0xc01cc301`, exceeding signed 32-bit range. This establishes a
specific executable/JIT memory-layout mismatch, not RAM exhaustion or a Vulkan,
HDR or controller initialization failure. Debugging did not change system-wide
ptrace settings or write application memory.

A separate executable, `proton-layout-trial.exe`, in the copied Windows build
directory now has preferred image base `0xf0000000`. Only the PE image base,
79,553 recorded DIR64 relocations and stale checksum were changed; the original
copied executable and Windows PC installation remain unchanged. Steam still
uses the same shortcut ID, Proton 10 prefix, arguments and portable user data.
The earlier full-library rebase trial did not start successfully; it was
superseded by this minimal relocation-only copy, not applied to the original.

The repaired trial passed JIT setup, initialized Vulkan, mapped the NVIDIA driver
and remained running on repeated inspection. The application log reported zero
`Error` entries during that observation. The user subsequently confirmed visible
gameplay and working controller input, with the DLSS setting accessible. The user reported
slower performance than the AppImage. A running sample showed about three CPU
cores occupied by compilation threads and four CPU cores of emulation work,
alongside verbose Wine SEH/unwind logging writing roughly 0.4 MiB/s. No memory
pressure stalls were present during the sample. These observations do not yet
quantify Proton overhead independently of compilation or diagnostic tracing.

After the user closed the game, `PROTON_LOG` and `PROTON_LOG_DIR` were removed
from this shortcut, retaining all current application settings including DLSS.
Steam was restarted and the game relaunched for a clean comparison. Proton 10
defaults to `WINEDEBUG=-all` without diagnostic logging. Compare the same scene
after shader compilation settles before changing graphics or CPU settings.

The clean comparison exposed a separate runtime packaging issue: the in-app
NVIDIA downloader had installed only `sl.interposer.dll` and `nvngx_dlss.dll`.
The logs explicitly showed Streamline result 8 (no plugins) and FSR 3.1 fallback,
so the initial user-visible DLSS setting did not establish working DLSS.
Added the missing production `sl.common.dll` and `sl.dlss.dll` alongside those
files in the existing private NVIDIA runtime directory. Both existing files were
verified byte-for-byte against the same official Streamline 2.14.16 archive
before adding the plugins; no existing DLL was replaced. Official x64 archive:
`https://github.com/NVIDIA-RTX/Streamline/releases/download/v2.14.16/streamline-sdk-v2.14.16.zip`
SHA256 `32041e51db0cab709a271b72a352281b690c2abbd669a827809401a5dd23956b`.

After the user exited and the game was relaunched, the application reported
Streamline 2.14.16 / DLSS 310.9.16 started, required Vulkan device extensions
enabled, and **NVIDIA DLSS is available through Streamline**. NVIDIA updater,
optional hook/latency warnings remain; do not claim those subsystems are working.
Compare actual gameplay before attributing all remaining overhead to Proton.
Future NVIDIA runtime updates should keep these four files at matching release
versions. The updater's two-file download alone is insufficient for this build.

`UbuntuDesktop/Gaming/prepare-proton-executable.py` reproduces this copy without
third-party Python dependencies, refuses existing destinations, signed images,
unsupported relocations and malformed tables, and never edits the source file.
Its output was compared byte-for-byte against the running trial. Five dedicated
unit tests plus the ten existing isolation/Proton setup tests pass. Regenerate
the prepared copy from the new original after any application update; do not
silently replace it with an unprepared release or modify the Windows PC copy.

The immediate pre-layout shortcut backup is
`/home/gaming/Emulation/storage/additional-emulator/shortcuts.before-layout-trial.vdf`.
Restoring only this entry's executable from that backup undoes the layout trial
but returns to the known failing unmodified Windows executable. The native
backup below remains the usable rollback if the Proton trial is unsuitable.

To return to native, close Steam and restore only this shortcut's `exe`,
`StartDir` and `LaunchOptions` from the backup, and remove only its new
`CompatToolMapping` entry. Preserve unrelated subsequent Steam configuration
changes. The native Applications launcher is usable as a fallback without
restoring Steam configuration. Never run native and Proton instances against
the same saves simultaneously. These separate configurations should not be
added wholesale to Syncthing.

`configure-additional-emulator-sync.py desktop|nas` runs as the Syncthing owner
and uses the local REST API. It clones the existing save/profile folder settings,
adds only the two new shares, and saves a private full configuration backup in
`~/.local/state/syncthing/manual-backups/additional-emulator-<UTC timestamp>/`.
These backup files contain credentials and must not be committed.

To stop this sync, remove only the two new folders from Syncthing on each device;
retain their on-disk data. Do not restore a whole old Syncthing configuration over
later unrelated changes. Original launcher/configuration backups from the local
isolation step are under the gaming user's
`~/.local/share/emudeck-backups/additional-emulator-<UTC timestamp>/`.
