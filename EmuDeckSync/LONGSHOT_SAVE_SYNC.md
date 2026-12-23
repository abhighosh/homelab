# Longshot profile saves and existing Syncthing share

Repaired on Ubuntu Desktop, 22 December 2026. Launcher 2.2.1 stopped before
starting the game with `profile_unwritable`: its legacy-save migration refused
the symbolic link in `~/.local/share/longshot/save/`. That link was healthy and
pointed at the existing isolated emulator save share; do not replace it with an
independent save copy or remove that Syncthing share.

The current launcher uses
`~/.local/share/longshot/profiles/default/saves/save/<account>/`, as documented in
[the upstream saves guide](https://longshot.magicbean.dev/saves/).

## Installed layout

- Canonical files remain on the game SSD, inside the existing
  `additional-emulator-saves` send/receive Syncthing folder.
- A bind mount exposes that account directory at the new default profile's
  save account directory. The game sees an ordinary directory, not a symlink;
  both paths have the same device/inode and access the same files.
- The legacy link is retained, so older launches use the same files too.
- No Windows or NAS paths, Syncthing devices, or folder configuration changed.
- Only the default profile is wired this way. Other profiles remain separate.
  Profile settings, mod data and scratch directories remain local.

The [fstab template](assets/longshot-save-bind.fstab) omits local identifiers.
Use the game SSD mount name for both `<SSD_UUID>` occurrences. Take
`<EMULATOR_PROFILE>` and `<TITLE_ID>` from the existing synced save path,
and `<LONGSHOT_ACCOUNT>` from the launcher's default profile. The two
account identifiers are distinct. On the configured host, refer to the
existing entry in `/etc/fstab`; do not append a second entry.

The mount uses
systemd automounting and requires the game SSD mount. The underlying empty
mountpoint is root-owned, mode `000`, so a missing mount cannot silently become
a writable second save directory. `nofail` keeps the optional save mount from
putting Ubuntu into emergency mode. The source directory's permissions and
contents were not changed.

Never run the game and another emulator/device against this save concurrently.
Wait for Syncthing to finish before changing devices. This preserves the
existing save-file layout; it does not introduce conflict merging.

## Verification and backup

The new path is writable as gaming, is not a symbolic link, and has the same
device/inode as the canonical save directory. All 17 save files matched the NAS
by an aggregate SHA-256 comparison. Syncthing reported idle, zero errors and
zero needed files/bytes. No save contents were printed.

After the user launched through Steam and made a normal in-game save, the game
reached `game_ready`. The live process uses `--profile` with the intended default
profile. Its `save-work/` location is a local staging area: committed data is
published to the mounted `save/<account>/` directory, not synced from the scratch
area. All 19 files after the new save matched Desktop/NAS aggregate checksums,
including matching latest modification times. The NAS share remains send/receive
with Ubuntu Desktop and Windows; Windows was offline at verification and had
pending changes to receive on its next connection. Neither peer nor share was
paused. Do not claim Windows has already received the new save while it is offline.

Root-only backup on Ubuntu Desktop:
`/var/backups/longshot-profile-20261222/`

- `fstab`: original mount configuration;
- `profile-and-legacy-link.tar.gz`: pre-repair profile and legacy link;
- `shared-saves.tar.gz`: pre-repair save files, verified readable as an archive.

No reboot was required or performed; the generated automount is active now and
configured to start on subsequent boots.

## Updates and rollback

The bind mount is outside the application/build directories, so replacing the
launcher or rebuilding the game should not remove it. Check the active profile
path if an upstream update changes save layout. Do not delete/recreate the
mounted profile or run save-import/replacement tools blindly against it.

For rollback, close the game and launcher first. Stop this account's `.mount`
and `.automount` units (names from `systemd-escape --path --suffix=mount` and
`--suffix=automount`), remove only its fstab line, and reload systemd. Keep the
canonical synced saves and legacy link intact. Restoring the original fstab
wholesale is appropriate only if no unrelated changes have occurred since this
backup. Do not restore old save contents unless deliberately reverting progress.
