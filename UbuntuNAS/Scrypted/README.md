# Scrypted on ubuntu-nas

Scrypted consumes the already-repaired Nest stream at
`rtsp://127.0.0.1:8556/nest`. Do not add a second client to Starling. Frigate
and the Nest relay remain independent of Scrypted plugin recovery.

## Outside/Nest motion recovery (19 October 2026)

HKSV stopped recording while live video and Frigate recording remained usable.
The Video Analysis plugin repeatedly logged:

```
[Outside 1] VideoAnalysis is hung and will terminate: waiting first result
```

Fresh isolated FFmpeg/OpenCV sessions worked, including the automatic pipeline's
300×300 grayscale/4 fps parameters. The automatic long-lived session did not.
Before recovery, Video Analysis had about 44,960 internal RPC/proxy objects,
OpenCV about 29,962, and OpenCV had 18 pending `__anext__` requests. Reloading
**only `@scrypted/objectdetector`** restored the automatic decoder and reduced
those counts to tens of objects and 0–1 pending requests. No camera, HomeKit,
OpenCV, container, Frigate, or relay restart was required.

Installed versions were server 0.145.0, Video Analysis 0.1.77, OpenCV 0.0.92.
The latter two matched npm's latest published versions when checked.

The installed analysis timeout resolves its cancellation signal, but the loop
checks that signal only after the asynchronous detector returns another result.
A stuck result can therefore survive cancellation and accumulate abandoned
sessions on retries. This explains the failed recovery and backlog; the original
trigger for the first stalled internal RPC session is **not proven**. Do not
describe the watchdog as an upstream bug fix or proof of Apple/iCloud recording.

### Narrow recovery safeguard

`motion-watchdog.cjs` runs once per minute inside the existing container through
the NAS user's crontab (`motion-watchdog.cron`). It reads Scrypted's own buffered
Video Analysis console via the authenticated local SDK and:

- Establishes a baseline after startup/plugin PID changes, ignoring old history.
- Requires two distinct **new** Outside first-result hangs within 10 minutes.
- Requires the camera to be online with the expected OpenCV mixin.
- Reloads only Video Analysis, never HomeKit, camera plugins or the container.
- Enforces a 15-minute cooldown and a maximum of three recoveries per six hours.
- Logs failed checks/recovery-limit warnings instead of escalating to a broad
  restart. No motion in a quiet scene is not a fault.

This is failure-triggered recovery, not a scheduled restart. It performs no extra
video decoding or motion analysis. It does not detect every possible HKSV fault;
it specifically covers the observed failure signature. A recovery-limit warning
requires manual investigation. HomeKit/cloud failures still need separate checks.

Credentials and small persistent state live under
`/server/volume/motion-watchdog/` (directory mode 0700, token mode 0600), outside
Git. Enrollment copies the existing local admin token from a temporary private
database copy; it creates no new user and never edits the live database.
Re-enroll if that token is revoked. The SDK connection is loopback-only.

Deployment (on the NAS, copy the source script/cron file there first):

```sh
docker cp motion-watchdog.cjs scrypted:/tmp/motion-watchdog.cjs
docker exec scrypted node /tmp/motion-watchdog.cjs --enroll
docker cp motion-watchdog.cjs scrypted:/server/volume/motion-watchdog/motion-watchdog.cjs
docker exec scrypted node /server/volume/motion-watchdog/motion-watchdog.cjs
```

Add the line from `motion-watchdog.cron` with `crontab -e`, preserving other jobs.
On initial deployment `abhi` had no existing crontab. The script/state survive
container recreation through the existing volume mount. The cron job survives
NAS reboot and does not require an interactive login.

Status and recovery history:

```sh
docker exec scrypted node /server/volume/motion-watchdog/motion-watchdog.cjs --status
journalctl -t scrypted-motion-watchdog --since today
crontab -l
```

`checked`, `lastRecovery`, and `recoveries` are Unix milliseconds. Quiet successful
checks produce no log output. Status file modification confirms cron execution.

Rollback: use `crontab -e` and remove only the watchdog line. The private state
and credential can remain inert in the volume, or be removed after confirming
the job is disabled. No camera or HomeKit configuration needs reverting.

Tests (requires Node; available inside Scrypted):

```sh
node --test motion-watchdog.test.cjs
```

Six tests cover log filtering/deduplication, old history, quiet scenes, actual
repeated failures, cooldown/budget/offline/PID safeguards, and failure expiry.
