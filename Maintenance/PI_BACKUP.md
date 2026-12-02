# Pi SD-card backup recovery — 8 November 2026

## Current revision: SSD staging / per-application pauses

The SSD-staging implementation is now installed on the live host. Its first
test safely rejected a voice process that required forced termination, then
restored it. Voice model downloads and generated training caches are now
classified as online/reproducible assets; voice is no longer paused. The
corrected live test completed successfully at 17:42:45 GMT, including SD
publication, sync and retention cleanup. All 17 original containers recovered
without manual intervention. The weekly schedule is unchanged.

New workflow:

1. Check the SD mount and resolve the reviewed plan against Docker mounts.
2. Make an online system/boot seed on the SSD at
   `/var/lib/pi-settings-backup/staging`, private to root. Its own directory,
   swap, reconstructible Docker engine/image storage, selected caches and
   downloaded ESPHome build tooling are excluded. Named-volume application
   data is included separately, not lost with the engine exclusion.
3. For each of nine groups, pre-seed its data online, record original running
   IDs, stop only those writers, perform a checksummed SSD final copy, and
   restart them immediately in reverse dependency order. Originally stopped
   containers remain stopped. Forced-kill/OOM exits reject the backup rather
   than presenting a crash-state database copy as clean.
4. Wait for configured container health checks before continuing. Record
   stop/copy/restart and readiness durations. Docker itself is never stopped.
5. After every group has recovered, estimate destination space and transfer
   the stable SSD tree to the SD snapshot. Copy, retention cleanup, and final
   sync occur with services online. Only a successful synced copy is published.

Related writers are grouped: Zigbee2MQTT with Mosquitto, and Komodo Core,
Periphery, MongoDB and their shared keys. Stateless metrics/proxy containers
and Homepage stay online. Voice also stays online: its downloaded models
(including the supplied read-only lexicon database) and regenerated training
files are copied as disposable/rebuildable assets, not treated as an atomic
user database. Voice configuration and credentials remain in the ordinary
system/settings seed. The plan distinguishes ordinary live settings, these
reproducible voice assets and discardable logs from data needing quiescence.
New/unclassified writable mounts and cross-group shared data fail validation
before any service pause. Do not deploy containers or run OS upgrades during
a backup. Each application is consistent at its own capture time; this is
not a globally atomic filesystem snapshot of all applications together.

The SSD seed is reusable and is not deleted after each run. It is frozen for
the entire SD transfer by the backup lock. Before the next run it is rebuilt
and every application is finalised again; an online seed alone is never
published as a valid snapshot. Allow roughly one system/data copy of SSD
space; there were about 392 GiB free before staging. The SSD free-space check
adds a 5 GiB reserve and conservatively allows a full application-data copy.

Install on the Pi (no service interruption during installation):

```sh
sudo bash /home/abhi/Docker/Maintenance/install-pi-settings-backup
```

The installer archives the previously installed script privately under
`/var/lib/pi-settings-backup/pre-ssd-staging-20261108/`, installs the new script
and `/etc/pi-settings-backup-plan.json`, and retains the error-recovery drop-in.
It does not start a backup. It shares the backup lock to avoid mid-job changes.
The plan can be inspected without a pause:

```sh
python3 /home/abhi/Docker/Maintenance/pi-settings-backup.py --plan
```

After installation, test once with the documented systemd start command and
check `application-consistency.json` in the completed snapshot for measured
group timings. Verify the private SSD seed and SD copy contain all reviewed
data paths; confirm DNS/HA are online during the SD phase and all original
containers recover. Twenty-one tests currently pass, including real local
rsync checksum behavior on same-size/same-mtime seed files.

Corrected live-run timings measured on 8 November (seconds):

| Group | Stop/copy/restart | Healthy/ready |
| --- | ---: | ---: |
| Home Assistant | 20.69 | 26.79 |
| MQTT / Zigbee | 2.24 | 8.60 |
| Proxy | 4.32 | 10.49 |
| Komodo / MongoDB | 4.83 | 11.26 |
| Omada | 64.38 | 127.78 |
| OpenWebUI | 10.13 | 36.68 |
| Uptime Kuma | 1.51 | 7.64 |
| ntfy | 1.20 | 7.32 |
| DNS | 7.50 | 13.58 |

At the start of SD transfer, all 17 original containers were healthy/running,
no recovery manifest remained, and Docker's daemon start timestamp was still
09:09:40 (not restarted by the staging workflow). HA and Homepage HTTPS were
200. SQLite quick_check passed against the staged HA, NPM, OpenWebUI and Kuma
databases using immutable/read-only connections. Destination estimate with
reserve was 5.82 GiB. This is not a full disaster-restore exercise.

Final verification: the corrected run lasted 17:26:01–17:42:45 GMT (16m44s),
but services were online throughout the slower SD transfer and cleanup.
The morning and evening 8 November snapshots are retained; the older
1 November snapshot was removed by retention and is no longer recoverable
from this card. No incomplete snapshot remained. The SD filesystem finished
at 65% used, about 20 GiB free. Representative HA, Mosquitto and Zigbee2MQTT
configuration files matched the frozen SSD seed by checksum. All 21 offline
tests passed again. The timer remains active and Docker was not restarted.

Diagnostic safety: use whitelisted container status fields. Full Docker
`ps --format '{{json .}}'` output can expose credentials in command lines;
the voice service's upstream command-line token is one such example. Never
publish unredacted full command-line/inspect dumps.

Restore note: Docker engine state/images are deliberately not captured. Use
the saved Compose files to reconstruct containers and named volumes, with
services stopped while their preserved data is restored. Do not expect copied
volume directories alone to replace Docker's volume registration. Preserve
UID/GID, permissions, ACLs and xattrs. This is a system/settings and consistent
application-data backup, not a raw bootable image or a tested disaster restore.

The incident and earlier full-copy test below are historical evidence, not
the new per-application design.

## Incident and cause

The weekly snapshot started at 03:49 GMT. At 04:01 rsync failed with ENOSPC
while copying `/var/swap` (a 2 GiB runtime swap file). The 59 GiB SD filesystem
was 100% full. Two complete snapshots (25 October and 1 November) and the
8 November partial snapshot were present. Exact per-snapshot exclusive sizes
have not yet been measured; hard links make ordinary directory sizes misleading.

The original script pruned completed snapshots only **after** a successful
copy and did not remove failed `.incomplete` snapshots. Consequently it could
run out of space before reaching retention, then retain the failed copy too.
It restored the Docker daemon, but did not explicitly restore its previously
running container set. Mosquitto remained exited after the daemon restart;
ESPresense updates stopped and Zigbee2MQTT repeatedly failed to connect.
MQTT and Zigbee2MQTT were restored manually, and HA confirmed the phone in
Kitchen and room tracking resumed. The Pi's main SSD was not full.

## Replacement behavior

`pi-settings-backup.py` replaces the old executable at the same path, keeping
the existing weekly timer and filesystem-snapshot layout.

- Verifies the SD filesystem UUID/type before cleanup/copy.
- Deletes date-named failed partial snapshots before beginning.
- Keeps up to two completed snapshots; prunes oldest completed snapshots
  **before** copying if the incremental estimate plus 2 GiB reserve won't fit.
- **Never deletes the newest completed snapshot to fit a new backup.** If the
  card is still too small, it fails clearly rather than deleting the last
  usable backup. A larger card or narrower backup scope is then needed.
- Excludes known and active swap files plus the transient recovery manifest.
- Estimates changed data using an rsync dry-run against the newest complete
  snapshot, once online and again with Docker stopped for consistency.
- Records the exact running container IDs privately before stopping Docker;
  starts any that did not restart themselves after restoring the daemon.
- Runs recovery on success/error/SIGTERM. A systemd `ExecStopPost` provides
  another recovery attempt after main-process failure. Failed recovery keeps
  its manifest so it can be retried. A total power loss still relies on the
  normal boot process; a subsequent backup/recovery invocation can use the
  manifest. This is not a replacement for independent availability monitoring.
- Removes a failed partial copy, and publishes a snapshot under its complete
  date name only after both filesystem copies and sync succeed.

## Install and verify

Run on the Pi:

```sh
sudo bash /home/abhi/Docker/Maintenance/install-pi-settings-backup
```

The installer archives the original script privately under
`/var/lib/pi-settings-backup/pre-space-fix-20261108/`, installs the replacement
and service recovery drop-in, reloads systemd, and removes **only incomplete
snapshots**. It leaves all completed backups intact, prints remaining space,
and clears the old failed-service flag. It does not stop Docker or run a backup.
The failed partial snapshot is not a usable backup and is unrecoverable after
cleanup; the two completed snapshots remain available.

After reviewing installation/space results, a real backup test can be run with:

```sh
sudo systemctl start --no-block pi-settings-backup.service
journalctl -u pi-settings-backup.service -f
```

This test temporarily stops Pi containers (including DNS/HA) during the copy.
Do not test by stopping Docker independently: let the backup script capture
the original running set. Stop following logs with Ctrl-C; this does not stop
the service. Verify service success, free space, two completed snapshots, and
all original containers running afterwards, including Mosquitto, Zigbee2MQTT,
HA, and room tracking.

Offline tests (no Docker or actual backup disk access):

```sh
python3 -m unittest discover -s Maintenance -p test_pi_settings_backup.py -v
```

Installation verified on 8 November: installed executable matches this source,
the systemd recovery drop-in is loaded, and the weekly timer remains active.
The installer removed the failed 8 November partial copy, leaving about 9.5 GiB
available. Both completed snapshots also contained distinct, fully allocated
2 GiB `/var/swap` copies (one link each). Those two exact archived files were
removed under the backup lock after filesystem/path checks, reclaiming another
4 GiB; about 14 GiB is now available (76% used). Other completed-snapshot
contents were preserved. The live `/var/swap` file was not changed; the active
swap device reported by `swapon` was zram.

The replacement passed ten offline tests. After a full-system restore from
either cleaned snapshot, recreate swap if needed rather than expecting the
former `/var/swap` contents to be restored.

## Full test results — 8 November

- First preflight exposed an rsync 3.5.0 dry-run/xattr problem against not-yet-
  created destination directories. It failed before stopping Docker. Estimation
  now uses `-aH`; the real root copy still uses `-aAXH`. Regression coverage
  confirms this distinction. Corrected source was installed before retrying.
- Successful run: **08:37:09–09:10:09 GMT**, exit status 0.
- Preflight estimate with reserve was 13.55 GiB, against 13.46 GiB free. The
  oldest complete snapshot (25 October) was removed before stopping Docker;
  1 November was preserved. Final retained snapshots: 1 and 8 November.
- Copied 12,315,432,982 root-data bytes and 82,472,196 boot-data bytes. Root
  logical snapshot size reported by rsync was 33,484,563,529 bytes; unchanged
  files use hard links. The SD card finished at 82% used, about 11 GiB free.
- Root and boot copies completed at 09:06:35. Final sync took over three
  minutes and the kernel reported a blocked SD detection worker and blocked
  sync task. No read/write failure was reported. This is not a hardware-health
  certification; sustained SD I/O was clearly slow.
- Docker stopped 08:38:07–08:39:07. To avoid further needless downtime once
  both copies were complete, Docker and the saved container set were restored
  explicitly at 09:09:27–09:09:40 while sync finished. The job then completed
  its own idempotent recovery check and cleared its manifest at 09:10:09.
  Thus the success-path recovery ran, but this was **not** a fully unattended
  service-recovery test. Failure recovery remains covered by offline tests.
- All 17 previously running containers were verified running afterwards;
  configured container health checks became healthy. MQTT and Zigbee2MQTT
  online; HA and Homepage HTTPS returned 200. Phone and cat room updates
  resumed, hall light remained available, and Hue button automation enabled.
- Backed-up HA YAML, Mosquitto credential database and Zigbee secrets matched
  their live source files by checksum. Swap absent from new snapshot; no
  incomplete snapshot remained. This was not a full disaster-restore drill.

**Improvement identified by the earlier test:** roughly 31 minutes of service interruption is too
long for DNS/Home Assistant. Do not describe this method as a brief pause.
Consider online pre-seeding followed by a short, quiescent final rsync and
restoring services before final SD sync, or scoped per-service backups. That
was not implemented during that test. The new revision above now implements
this design and has passed the corrected live installation/timing test.
