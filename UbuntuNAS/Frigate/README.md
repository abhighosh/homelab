# Frigate on ubuntu-nas

## Security maintenance — 6 December 2026

Compose now pins Frigate `0.18.4` and MediaMTX `1.22.1`. Frigate's release
includes the nginx-vod update and an API account-creation security correction.
The existing camera inputs, recording policy, Intel acceleration, authentication,
and Nest transcoder image/settings are unchanged. Scrypted's separate local
IPC backport is retained unchanged.

The new image passed native config validation. A verified stopped backup of the
Frigate database, config, JWT secret, optional HomeKit config, previous database
and model cache is on the NAS at
`Maintenance/backups/frigate-20261206T204829Z`. The archive is private and excludes
recordings. Earlier `204458Z` and `204612Z` backup attempts did not pass and must
not be selected for rollback. Original Compose/image metadata accompanies the
successful archive. MediaMTX uses the same Compose file and has no mutable data.

After recreation, restart `go2rtc-kiosk-proxy` so nginx resolves Frigate's current
container address. All six cameras returned to approximately 5 fps with fresh
recordings; the detector ran around 14 ms. The Nest transcoder reconnected to
the new relay without a restart or another Starling client.

## Browser live-view allowlist — 3 November 2026

go2rtc's API allowlist must include `/api/ws` alongside `/api/streams` and
`/api/webrtc`. Without it, authenticated Frigate browser live-view WebSocket
requests return 404 while snapshots, recording and other viewing paths work.
Keep configuration/debug APIs blocked. The separate authenticated Kiosk proxy
continues exposing only its existing discovery and WebRTC routes.

Deployed the narrow allowlist change and restarted only go2rtc through its native
supervisor. All six live-view WebSocket handshakes returned 101 through the public
Frigate hostname; unauthenticated requests returned 401 and `/api/config` remained
404. Backup: NAS `Maintenance/backups/frigate-live-ws-20261103/config.yml`.

Git-backed Frigate configuration for continuous recording from five Tapo C225
cameras and the Nest stream supplied by Starling Home Hub.

## Design

- Each Tapo supplies one `stream1` connection for recording, live view and
  the low-rate camera/API frame. Frigate copies the original stream to disk.
  This avoids exhausting the cameras' stream capacity alongside Tapo Care and
  HomeKit.
- Frigate's bundled go2rtc owns those RTSP connections and restreams them
  internally, avoiding duplicate connections from Frigate components.
- Starling permits only one RTSP client. The N150-backed `nest-transcoder` owns
  that connection, repairs the stream once, and publishes it to `nest-relay`.
  Frigate and Scrypted independently consume the repaired relay output.
- Starling's exported RTSP stream contains invalid H.264 frames and regressing
  timestamps. The faults were reproduced while decoding Starling directly
  with Scrypted stopped, in both Starling local and cloud streaming modes.
  Local mode is less damaged and must remain enabled.
- `nest-transcoder` deliberately decodes Starling in software with GStreamer's
  libav decoder, which can discard frames explicitly marked as corrupt. Its
  `videorate` stage holds the previous clean picture across the resulting
  gaps, so decoder concealment damage is never baked into the repaired
  stream. Raw video and audio then cross a local FIFO to FFmpeg; the N150
  iGPU's QSV media engine performs the H.264 encode and produces a
  new 1080p15 H.264/AAC stream with a two-second GOP and regenerated
  timestamps. A small top-left `YYYY-MM-DD HH:MM:SS` overlay uses the host's
  `Europe/London` wall clock and matches the existing Tapo timestamp style.
  Starling has been observed
  switching between 15 and 24 FPS. Normalising to the lower rate preserves
  every frame in 15 FPS mode and drops excess frames in 24 FPS mode instead of
  manufacturing frames when the source slows down. `nest-relay` makes the
  repaired stream available inside the Compose network and on host loopback
  port `8556` for Scrypted. Frigate records directly from the relay and uses
  the same stream for go2rtc live view. The relay is not exposed to the LAN.
- The N150 iGPU also performs Frigate's H.264 decode/scaling through QSV and
  object inference through OpenVINO. Detection and motion processing run at
  640x360 and 5 FPS on all six cameras. People, cats and dogs are tracked on
  every camera; cars are additionally tracked in the garage.
- Frigate 0.18 reads Intel utilization from per-client DRM counters on the
  NAS kernel (6.5 or newer); it needs neither `CAP_PERFMON` nor privileged mode.
  Compose exposes only the N150 render node.
- Recordings are retained continuously for 30 days.
- Nest recording copies the repaired H.264/AAC stream without another audio
  encode (`preset-record-generic-audio-copy`). Tapo audio still converts from
  PCMA to AAC for recording compatibility.
- Person snapshots are retained for one day for the Echo detection stills;
  other snapshot labels have zero-day retention. Frigate 0.18 always stores clean
  WebP snapshots; display snapshots are obtained through the JPEG API at 720px
  high and quality 85. Birdseye remains
  disabled. Recordings and go2rtc live
  streams retain their original 1920x1080 resolution; the lower resolution is
  used only for motion/object analysis.
- Port `8971` is the authenticated TLS UI/API. Port `1984` is owned by a Basic-authenticated nginx sidecar
  exposes only
  go2rtc's `/api/streams` discovery and `/api/webrtc` signalling endpoints to
  authenticated LAN clients such as Kiosk Satellite; configuration, editor
  and debug endpoints remain unavailable. The unauthenticated port `5000`
  is deliberately not published. Docker binds the UI only to the stable LAN
  address. A persistent Tailscale Serve TCP forward exposes the same port to
  the tailnet after Tailscale is ready, so Docker does not fail during boot
  while waiting for `tailscale0`. RTSP and WebRTC remain LAN-only.

## Host paths

### Upgrade to 0.18.3 (6 December 2026)

Upgraded only Frigate from 0.18.2 to 0.18.3 after validating the existing mounted
configuration with the new image (`python3 -u -m frigate --validate-config`).
The read-only migration warning remains expected; validation passed. This
maintenance release includes nginx/security fixes and tighter go2rtc execution
and variable-expansion restrictions; existing stream configuration was retained.
Release: <https://github.com/blakeblackshear/frigate/releases/tag/v0.18.3>.

The database was copied while Frigate was stopped. Private rollback copies of
the database, original Compose and camera config are on the NAS under
`/home/abhi/Docker/Scrypted/backups/camera-maintenance-20261206.kIgjWb/`.
The original image is retained. For rollback, stop Frigate before restoring the
matching database/config and original Compose; never replace a running SQLite
database. Nest relay/transcoder images and configuration are unchanged.
The Kiosk go2rtc proxy was restarted after recreation to refresh its cached
Frigate upstream address.

### Upgrade to 0.18.2 (1 November 2026)

Production was upgraded from 0.17.2 to 0.18.2. The config was validated against
the new image before deployment: removed `record.sync_recordings` and
`snapshots.clean_copy`, advanced the schema to `0.18-0`, and removed
`CAP_PERFMON` from Compose. The separate Nest repair image is unchanged.
Configuration and SQLite backups (including a final stopped database) are in
`/home/abhi/Docker/Frigate/backups/pre-0.18.2-20261101` on the NAS. Downgrading
requires restoring the old config/Compose and database, not only the image tag.

The config intentionally remains read-only and Git-managed. Frigate logs that
it cannot automatically migrate a read-only config even when the schema is
already current; future upgrades must continue to migrate/validate it offline.
Its new graphical config editor cannot persist changes with this deployment.

Post-upgrade checks confirmed all six cameras receiving approximately 5 FPS,
fresh recordings, OpenVINO GPU inference, authenticated Kiosk stream discovery,
normal/silent Echo RTSP tracks and the Home Assistant event-snapshot proxy.
Nest briefly retried until the repair relay published at startup, then recovered.
The release also emits nginx `go2rtc_stream_proxy` uninitialized-variable
warnings on successful API requests; no local nginx/auth patch was applied.

Runtime data is deliberately outside Komodo's disposable Git checkout:

- `/home/abhi/Docker/Frigate/data` - database, generated certificates and model cache
- `/home/abhi/Docker/Frigate/secrets` - camera and restream credentials
- `/srv/frigate` - dedicated surveillance disk mount and recordings

Do not deploy until `/srv/frigate` is mounted from the surveillance disk. If it
is merely an ordinary directory on the root filesystem, recordings could fill
the OS disk.

## Secrets

Create the credential source files under `/home/abhi/Docker/Frigate/secrets`, mode `600`.
The derived `go2rtc_api_htpasswd` contains only a one-way password hash and must
be mode `644` so the unprivileged nginx worker can read it:

- `tapo_rtsp_user`
- `tapo_rtsp_password`
- `starling_nest_rtsp_url`
- `go2rtc_user`
- `go2rtc_password`
- `go2rtc_api_user`
- `go2rtc_api_password`
- `go2rtc_api_htpasswd`
- `mqtt_password`

The Tapo values are the camera account created in the Tapo app, not the TP-Link
cloud account. Because they are embedded in RTSP URLs, percent-encode reserved
URL characters in both values. `starling_nest_rtsp_url` is the private RTSP
URL exported by Starling for the Nest camera. The transcoder must be Starling's
only client. Choose separate random credentials for go2rtc RTSP clients and
for the restricted Kiosk Satellite API; generate `go2rtc_api_htpasswd` from
those credentials for the nginx sidecar. `mqtt_password` must
match the dedicated `frigate` account generated by the Git-backed Mosquitto
stack on the Pi.

For example, locally encode a value without printing it into shell history:

```sh
python3 -c 'import getpass, urllib.parse; print(urllib.parse.quote(getpass.getpass(), safe=""))'
```

## Deployment order

1. In the Tapo app, create a Camera Account under Advanced Settings for every
   C225. Until this is done, the cameras do not listen on RTSP port `554`.
   Reusing the same dedicated, non-cloud camera account on all five cameras
   keeps the Frigate secret set manageable.
2. Confirm that Ubuntu can reach port `554` on all five reserved camera IPs.
3. Permanently mount the existing 4 TB surveillance disk at `/srv/frigate`.
   Use its filesystem UUID in `/etc/fstab`. The guarded systemd service below
   prevents Frigate from starting against the underlying OS filesystem.
4. Create the runtime directories and secret files.
5. Validate with `docker compose --env-file .env config` from this directory.
6. Save Starling's private Nest RTSP URL in `starling_nest_rtsp_url`. Configure
   Scrypted's Nest camera to use `rtsp://127.0.0.1:8556/nest`, and select
   `FFmpeg Frame Generator` as the OpenCV motion decoder. Enable Starling's
   local network streaming mode; its cloud mode produces substantially more
   H.264 and timestamp errors.
7. Add a Git-backed Komodo stack using `UbuntuNAS/Frigate/compose.yaml` and
   deploy it to `ubuntu-nas`.
8. Configure the persistent tailnet listener once on `ubuntu-nas`:

   ```sh
   tailscale serve --bg --yes --tcp=8971 tcp://192.168.0.10:8971
   ```

   `abhi` must first be configured as Tailscale's operator. Do not publish a
   second Docker port directly on the Tailscale address; that reintroduces the
   boot race this forward avoids.
9. Preserve the existing Frigate data directory so users, history and the
   recording index survive the migration.
10. Verify every live feed, recording playback, detection and disk growth
    before retiring the old deployment.

### Boot-safe startup

Frigate is started and continuously supervised by `frigate-stack.service`,
rather than Docker restart policies. All four containers use `restart: "no"`.
The service verifies that `/srv/frigate` is the expected recording filesystem
and is mounted read-write before startup, every 15 seconds, and immediately
before recovering a container. This prevents automatic startup on the NAS
system SSD when the HDD is absent, without preventing unrelated SSD-backed
services from booting. If the mount check fails while running, the supervisor
shuts down the camera stack and systemd retries guarded startup every 15 seconds.

Stopped or missing containers are started individually; containers marked
`unhealthy` by Docker are restarted individually. Recovery does not restart
unaffected services and is limited to once per container per 120 seconds to
avoid a tight restart loop. Containers still in their healthcheck startup period
are left alone. Healthchecks cover the conditions defined in Compose; they
are not a guarantee that every camera is producing usable recordings.

Stopping the systemd service shuts down the stack. Manage planned maintenance
with `systemctl stop frigate-stack`, since manually stopping a container while
the supervisor is active triggers recovery. The service follows Docker daemon
stops/restarts and is enabled as a Docker dependency for subsequent starts.

Install the supplied unit and verifier on the NAS:

```sh
sudo install -m 0755 systemd/verify-frigate-media /usr/local/sbin/verify-frigate-media
sudo install -m 0755 systemd/supervise-frigate-stack /usr/local/sbin/supervise-frigate-stack
sudo install -m 0644 systemd/frigate-stack.service /etc/systemd/system/frigate-stack.service
sudo systemctl daemon-reload
sudo systemctl enable frigate-stack.service
sudo systemctl restart frigate-stack.service
```

Do not start the service until the production configuration, secrets and
runtime database have been copied to the NAS.

Check supervision and recovery with:

```sh
systemctl status frigate-stack.service
journalctl -u frigate-stack.service -n 50
docker compose ps --all
```

## Nest repair checks

The transcoder must remain Starling's only client. Scrypted reads the repaired
relay from `rtsp://127.0.0.1:8556/nest`; Frigate reads the same relay over the
private Compose network. Scrypted should use `FFmpeg Frame Generator` for its
OpenCV motion mixin so motion analysis does not depend on Python Codecs worker
processes.

MediaMTX publishes only a loopback host port for Scrypted. GStreamer owns
Starling's sole RTSP connection and discards corrupt decoded frames instead of
allowing their concealed pixels into the output. FFmpeg consumes uncompressed
audio/video locally and uses the N150 iGPU only for the new H.264 encode. An internal
watchdog probes the relay every 15 seconds and terminates both stages after two
consecutive failures, covering a source or publisher stall. The container then
retries after two seconds. MediaMTX disconnects Frigate's readers and
Frigate's normal watchdog reconnects when the repaired publisher returns. The
five Tapo recording paths are independent of both Nest services.

This design intentionally spends a small amount of CPU on one 1080p15 decode:
the prior all-QSV FFmpeg pipeline concealed damaged macroblocks and then
encoded the visible smear into an otherwise valid output stream. In deployment,
the clean decoder and QSV encoder used roughly one quarter to one third of a
CPU core on the prior host; remeasure this on the N150 after cutover.
The timestamp is drawn while each clean frame is already in system memory,
before upload to the iGPU. Testing found no measurable additional CPU cost.
No motion mask is configured initially: its relative size and styling match
the five Tapo overlays that do not cause unwanted motion on this installation.
Use Frigate's Motion Boxes debug view before adding a mask if that behaviour
changes, because a mask should be evidence-driven and tightly scoped.

The repaired 15 FPS stream measured about 1.83 Mbit/s including audio, or
approximately 18.4 GiB/day for Nest. Its 3 Mbit/s video cap plus audio gives a
conservative upper bound of about 31.7 GiB/day. Together with the measured Tapo
rates, 30 days is projected at roughly 2.3 TiB under the measured rate and
about 2.7 TiB at the Nest upper bound, before filesystem and database overhead.
Both fit within the 3.7 TiB surveillance filesystem.

Useful checks:

```sh
docker compose ps
docker stats --no-stream frigate nest-transcoder
intel_gpu_top -d drm:/dev/dri/renderD128
docker exec frigate /usr/lib/ffmpeg/7.0/bin/ffmpeg \
  -hide_banner -loglevel error -xerror \
  -i /media/frigate/recordings/YYYY-MM-DD/HH/nest/SS.mp4 \
  -map 0:v:0 -map 0:a:0 -f null -
```

Frigate connects to the LAN-only Mosquitto broker on the Pi with a dedicated
account restricted to `frigate/#`. Home Assistant must use the same broker for
the official Frigate integration to populate its entities and events.
