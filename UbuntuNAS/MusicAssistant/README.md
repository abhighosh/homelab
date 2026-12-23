# Music Assistant

## 2.11.1 stable upgrade — 19 December 2026

Production uses `homelab/music-assistant:2.11.1-radio-history-timeout180`, derived
from the official stable 2.11.1 image. Kitchen - Sonos had a populated queue but
Spotify stopped with `Source stalled: no audio for 20s`, followed by `0s buffered`
on subsequent tracks. The underlying Soloist 2 buffering/sink deadlock is fixed
upstream by [server PR 8554](https://github.com/music-assistant/server/pull/8554),
included in this release. A temporary, same-version sink-gating backport was
tested successfully through two automatic boundaries, then superseded by this
stable upgrade at the user's request. No local Spotify patch is applied now.

The BBC client now defines `Station.item_id` and `LiveStation.item_id` as the
service ID (`id`), fixing the original Radio 4/browse mismatch upstream. The old
`bbc_live_ids.py` is no longer applied. The radio-history snapshot is retained,
adapted to 2.11.1's stop/fake-pause lifecycle and enqueued-item reset; snapshots
prefer the playing item's owner over the queue's later owner. Preserve the
native decorated stop action and teardown. The guarded media-resolution
deadline patch remains at 180 seconds. Audio quality is unchanged.

### Breaking-change review

- The homelab's six `guest-echo-show-*` identities already use normal **User**
  roles, with explicit `player_filter` and `provider_filter` restrictions. They
  are not MA's temporary Guest-role/join-code accounts, so the upstream removal
  of Guest-role player/queue control requires no role promotion or broader
  access. Keep the filters; do not replace these with unrestricted accounts.
- Sendspin 12 removes the legacy device-management API, not pairing/playback for
  older clients. The existing legacy-client compatibility setting is retained;
  device-side settings stay in Kiosk Satellite. No Echo credentials, IDs or fleet
  settings are intentionally changed. The server's native player-split migration
  also keeps `/data/settings.json.pre-player-split`; it is not a database backup.

Verification: 15 local patch regression tests pass, and the derived image compiles
the actual 2.11.1 patched modules. Production reports 2.11.1/schema 133 and is
healthy. The Kitchen Show 8 and Study receivers reconnected with their existing
IDs; powered-off Shows were not claimed as tested. All six restricted tokens
retain exactly one player, are denied user administration and the Kitchen Sonos
queue, and expose only the approved sources plus MA's native derived `builtin`
source. A direct Spotify request under a restricted token is denied. The
dashboard queue renderer and recent-history/Autoplay bridge both work; BBC live
browse returns Radio 4 with `bbc_radio_fourfm`, which also resolves normally.

On Kitchen - Sonos, the existing 251-item queue advanced through two automatic
boundaries after seeking near each track's end, with no source-stall, zero-buffer
or playback errors in the test log. Playback was stopped afterwards and volume
restored to 12%. This validates the boundary failure, not uninterrupted long-term
or every-device playback. Spotify's shared-client rate limits still caused brief
startup retries; those are independent of the fixed audio buffering deadlock.

The stopped, archive-verified pre-maintenance `/data` backup and old image metadata
are on the NAS at
`/home/abhi/Docker/Maintenance/backups/music-assistant-20261219T102635Z/`.
Pre-2.11 deployment files are in
`/home/abhi/Docker/MusicAssistant/backups/pre-2.11.1-20261219/`; the original
2.10.15 deployment is also in `pre-spotify-buffering-20261219/` alongside it.
The database migrates from schema 58 to 76. **Do not downgrade in place**: stop
MA and restore the complete matching pre-upgrade data and old image together.
Keep both old images and the verified backup until the upgrade is accepted.

## Playback resolution timeout — 7 December 2026

The derived image `homelab/music-assistant:2.10.15-radio-fixes-timeout180`
also increases `PLAY_REQUEST_RESOLVE_TIMEOUT` from 60 to 180 seconds. This is
the server deadline for resolving media for a play request (not just Spotify
playlists); it does not change browser connection timeouts, audio buffering,
Spotify backoff, retry counts, credentials or permissions. It gives cold
playlist requests more time to survive Spotify HTTP 429 waits, but does not
eliminate throttling or guarantee first-attempt success. A pending request may
hold playback coordination longer; avoid submitting duplicate play requests.

The guarded build patch fails if the upstream constant changes. Twelve local
regression tests cover this and the existing BBC/radio-history fixes. Retain
the previous `2.10.15-radio-fixes` image for rollback: select that image and
recreate only Music Assistant without rebuilding. The pre-change Compose and
Dockerfile are saved privately on the NAS under
`/home/abhi/Docker/MusicAssistant/backups/pre-timeout180-20261207/`.
No service data migration is intended by this same-version patch.

## Stable player-facing addresses — 10 November 2026

Following provider recovery, playback to Kitchen still stalled. Spotify logged
rate-limit retries and Sonos reported `ERROR_PLAYBACK_NO_CONTENT`. The automatic
webserver address had selected the NAS's LAN IPv6 ULA, and both webserver and
stream address settings were on `auto`. The relationship between that address
and each playback failure was not independently proven by the Sonos queue read.

Through the supported `config/core/save` API, the webserver internal `base_url`
is now pinned to `http://192.168.0.10:8095` and streams `publish_ip` to
`192.168.0.10`. Bind interfaces remain `0.0.0.0`, and the external proxy/Tailscale
access is unchanged. This avoids player-facing address selection changing with
interface order after boot. The previous settings are saved privately in the
HA runtime `/config/.storage/music-provider-recovery/network-before-*.json`.
Rollback only these two values to `auto` through MA's UI/API; do not overwrite
the whole live settings file. Spotify rate limiting is a separate issue and is
not fixed by either DNS retries or the address setting.

After saving, one normal resume of the existing Kitchen queue succeeded without
replacing its contents or changing volume. MA reported playing with progressing
elapsed time, and the Sonos's own AVTransport independently returned `PLAYING`,
`OK`, and `RelTime=0:00:26`. Playback was left running for the user's listening
check. This verifies Kitchen playback at that moment, not every Echo/source.

## DNS startup recovery — 10 November 2026

After the 9 November power cut, the server started at 21:12 while Pi DNS was
refusing queries. Spotify, BBC Sounds and Radio Browser failed to load and stayed
unavailable after DNS recovered. The container health check remained healthy;
Sendspin/players were independent of the failed music sources. On 10 November,
all three sources recovered through `config/providers/reload` without restarting
the server, changing credentials, or starting playback.

A small Pi user cron job runs every five minutes, including after reboot. It
executes `HomeAssistant/packages/music_provider_recovery.py` inside the existing
Home Assistant container and reuses the existing MA integration credentials.
There is no new token, listening service, HA restart, NAS root dependency, or
change to DNS servers. It is an integration recovery check, not a NAS watchdog.

The helper only reloads enabled Spotify/BBC/Radio Browser instances that are not
available and whose last error matches a narrow DNS failure signature. It checks
DNS readiness, rechecks availability/configuration immediately before mutation,
and defers all actions while any player is playing. Authentication errors,
intentionally disabled sources, healthy sources and unrelated providers are
untouched. Each failed source gets at most three attempts in a rolling hour;
an attempt is recorded before sending the request, including on timeout. The
counter clears on recovery. An unavailable MA/HA service is left for later checks,
never restarted. A transient provider failure during playback is retried only
after playback stops. Deliberately removing/disabling the provider prevents
recovery from enabling it again.

The helper has a 210-second overall deadline, 40-second reload deadlines and
nonblocking locks. Its runner has a 225-second timeout and rotates three logs of
at most 100 KB each under `~/.local/state/music-provider-recovery/` on the Pi.
Only generic outcomes are logged; credentials and stream URLs are never emitted.
Retry counters live in `/config/.storage/music-provider-recovery/`.

Install as the Pi's normal Docker-capable user:

```sh
python3 /home/abhi/Docker/Maintenance/install-music-provider-recovery.py
python3 /home/abhi/Docker/Maintenance/music-provider-recovery-runner.py
```

To disable, run `crontab -e` on the Pi and remove only the line tagged
`# music-provider-dns-recovery`. Other scheduled jobs and all music data remain.
The installer preserves existing jobs and privately backs up the previous crontab.
Do not restore an old complete crontab over later unrelated changes.

Unit tests exercise failure classification, healthy/disabled/authentication skips,
unrelated sources, playback deferral and the retry cap/expiry. Live healthy no-op
verification is separate from a real post-power-loss boot test.

## 6 December 2026 upgrade

Production runs `homelab/music-assistant:2.10.15-radio-fixes`. The official
2.10.15 source still needs both the BBC live-service ID correction and the
radio history snapshot/bookkeeping fixes. The loader now attributes the queue
after resolving the request, so the snapshot is inserted immediately before
that ownership change. The stop action's upstream decorator stays attached to
`_handle_stop`, not the snapshot helper. Ten patch regression tests pass, and
both patched modules compile during the derived-image build.

The verified stopped `/data` backup and original deployment metadata are on the
NAS in `Maintenance/backups/music-assistant-20261206T204028Z`. Keep that archive
and the old 2.10.9 image together for rollback; do not downgrade a migrated
database in place. The earlier onboarding notes below remain historical.

Verification: service healthy; HA 2026.12.0 integration loaded; the existing
history bridge returns five recent items and 13 queues with boolean Autoplay
states; BBC Radio 4 resolves with its corrected `bbc_radio_fourfm` ID. No audio
was started by the upgrade checks. Confirm actual playback on the desired Echo
or Sonos as a separate user test.

## 1 November 2026 upgrade (historical)

This upgrade deployed `homelab/music-assistant:2.10.9-radio-fixes`, derived from
the official 2.10.9 release. Both BBC live-list IDs and radio history bookkeeping
still require the local fixes: the upstream source was reviewed, the guarded
patches compile during build, and the eight patch regression tests pass.
Do not switch directly to the stock image without reviewing these fixes again.

Pre-upgrade deployment files and the stopped `/data` archive are stored privately
on the NAS at `/home/abhi/Docker/MusicAssistant/backups/pre-2.10.9-20261101`.
Keep the old `homelab/music-assistant:2.10.5-radio-fixes` image for rollback.
Restore matching data and deployment files while stopped if rolling back; do not
assume a database migrated by a newer version can safely run on the old version.
The setup notes below retain their original dates and describe initial onboarding;
current guest/owner and Autoplay behaviour is defined by the HA packages.

Post-upgrade verification: HA 2026.10.4 integration and all 14 Echo dashboard
views load; Sonos Kitchen/Hall and the online Study/Hall Sendspin receivers
rediscover with their existing player IDs. Kitchen's 215-item queue, Autoplay
and shuffle settings survive (audio stopped for maintenance). The live BBC
browse returns 72 stations with `bbc_radio_fourfm` for Radio 4. Native Autoplay
and shuffle toggled successfully on the idle Snug queue, then were restored
without starting audio. Recent-music reads include Radio 4 and existing playlists.
The stopped backup archive was checked before deployment. The old process did
not exit within its 60-second stop timeout; the archive includes SQLite WAL
files so the complete stopped data can be restored together.
Both backed-up databases (`auth.db` and `library.db`, with their WAL files)
passed SQLite `quick_check` after extraction into an isolated temporary
filesystem. The live service intentionally uses exclusive SQLite locking.
All six guest tokens were also checked: each still sees only its assigned
player/receiver and is denied user administration. This is a focused regression
check, not a complete authorization/security audit.

Runs on ubuntu-nas (192.168.0.10) with persistent runtime data on the OS SSD
at /srv/music-assistant. The UI is https://musicassistant.abhighosh.co.uk.
Nginx Proxy Manager forwards HTTP to 100.91.21.72:8095 with WebSockets enabled;
TLS terminates at the proxy. The local service remains http://192.168.0.10:8095.

Host networking is required for player discovery and audio streaming.
No Docker socket, device access or privileged container is needed.
Spotify credentials, users, API tokens and library databases remain outside Git.

## Local music library / guest-mode preparation

Local music lives on the NAS OS SSD at `/srv/media/music`, mounted read-only in
Music Assistant at `/media/music`. The native Local Files provider is configured
for that path. Upload owned/licensed files to the NAS, preferably organised as
`Artist/Album/Track.ext`; do not put them in the service data or Frigate HDD.
The mount does not give Music Assistant permission to edit/delete source files.

A pilot `guest-echo-show-1` identity has been prepared through the native API,
restricted to Master Bedroom - Echo Show and Local Files only. Its private token is stored in
Home Assistant runtime data, not Git or dashboard helpers. Read-only checks show
only the intended Echo and local music provider, with user management denied.
This is not a completed permissions audit: queue/direct-URI restrictions and
Kiosk protected switching still require testing. Guest mode is not enabled and
the Echo still uses its existing owner-mode account. Free radio sources are
configured as described below.

### UK radio configuration (4 October 2026)

BBC Sounds and Radio Browser are now configured. BBC Sounds has **Show local
radio stations** enabled, exposing 71 stations in its live browse list. It is
currently unauthenticated: sign in through its native settings if a station or
programme requires a BBC account. Radio Browser supplies commercial stations.
The pilot guest account permits these two sources plus Local Files, not Spotify.

An initial set of all BBC live listings and 21 common UK commercial stations was
selected (Heart Oxfordshire/UK/80s/90s/Dance, Capital UK/XTRA/Dance, Classic FM,
LBC/News, Smooth/Chill, Radio X, Absolute, Magic, Greatest Hits, KISS/KISSTORY,
talkSPORT/2). Sixteen were saved during initial setup; the remaining 76 were queued
through MA's native **Import 76 radio stations** background task. This checkpoint
does not imply that the task has finished or that all streams have been played.
Some station-add requests timed out after saving, during the metadata scan;
BBC Radio 4 also returned MediaNotFoundError in the initial attempt. Verify
playback before treating a station as tested. No audio was started by setup.

Manage stations in Music Assistant at https://musicassistant.abhighosh.co.uk:

1. **Settings → Music Sources** manages the providers. For BBC Sounds, enable
   Advanced → Show local radio stations to include local services.
2. **Browse → BBC Sounds → Listen live** shows the BBC list; **Browse → Radio
   Browser → By category → Country → United Kingdom** shows commercial stations.
   Search is an alternative; check the source/country because names can repeat.
3. Use a station's menu → **Add to library** to keep it in the **Radio** view.
   Favouriting is optional. Adding to the library and favourite status are distinct.
4. Remove unwanted saved stations using **Remove from library**, not by deleting
   a provider. Removing a provider also affects the guest source policy.
5. See **Settings → System → Background Tasks** for import progress/failures.

Keep guest radio mapped to BBC Sounds/Radio Browser. The separate **Add item from
URL** feature produces Builtin-source items, which are deliberately not permitted
for guest accounts. Normal station-library edits need no dashboard YAML or fleet
configuration changes. The final guest station selector is not deployed yet.

Radio 4 workaround: the BBC Sounds browse list in MA 2.10.5 supplies the network
ID `bbc_radio_four`, but the live-service resolver expects `bbc_radio_fourfm`.
The corrected `bbc_sounds://radio/bbc_radio_fourfm` entry has been added to the
native Radio library as **BBC Radio 4**. The browse list is now also corrected
using a minimal, version-pinned derived image (`Dockerfile` and
`patches/bbc_live_ids.py`): the live-list guard, station ID and provider mapping
use `station.id`, matching the native stream resolver and live-station adaptor.
This does not alter other browse/catch-up code or create a custom radio provider.

Rebuild with `docker compose build music-assistant`, then deploy with
`docker compose up -d --no-build music-assistant`. The patch validates the expected
upstream implementation and compilation during the image build. On a future MA
upgrade, review whether the upstream bug is fixed and remove the local patch/build
when possible; do not silently carry it across changed code. Rollback: restore
the service image to `ghcr.io/music-assistant/server:2.10.5` and omit `build`.

### Live-radio history fix

The derived image also applies `patches/radio_stop_history.py`. MA 2.10.5 excludes
radio from its explicitly enqueued item bookkeeping, so genuine station choices
can be recorded with `user_initiated=False` and omitted by the Echo's recents
filter. The patch includes Radio in that native list.

It also snapshots genuine radio listening before explicit stop teardown and
before a new selection overwrites queue ownership. This uses the native
`mark_item_played` writer with the original account, incomplete-play flag and
actual elapsed time. Sessions shorter than five seconds, missing/failed streams,
unattributed queues and non-radio items are skipped. Only one snapshot per radio
session is added; the native writer handles existing-row updates. A five-second
timeout bounds history work, and a failed history write must not block stop.
No separate recent-music store or shared-account history merge is introduced.

Both patches are checked against the expected pinned source and compiled during
build. Unit tests cover guards, user attribution, session deduplication, error
handling and patch placement. Review/remove both patches when upgrading MA.

End-to-end verification on 4 October: Radio 4 played on Master Bedroom - Echo Show for over eight
seconds as `echo panels`, then stopped. Native user-initiated radio history returned
`BBC Radio 4` / `library://radio/90`; refreshing the existing HA history sensor
populated the dropdown with BBC Radio 4 alongside the prior albums/playlists.
The test stream was stopped and the service health check passed.

Sonos is connected through Music Assistant's own Sonos provider. Existing
Home Assistant Sonos entities, CrowPanel controls and favourites are retained.
Echo Shows use Kiosk Satellite's native Sendspin receivers, each with its own
identity. Keep their player source on This device to keep local audio available.

The existing Echo music controls should remain available during initial provider
authentication and playback testing. Spotify authentication requires the user's
interactive consent; use Music Assistant Settings > Music Sources.

The Echo dashboard offers separate native Now Playing and optional Browse music
buttons. Now Playing opens Kiosk's lightweight player, not the Music Assistant
web browser, and requires a loaded track. Its source remains This device so the
Echo stays available as a Sendspin audio destination.

## Remaining dashboard onboarding

The native Home Assistant integration is configured. The Echo selector controls
media_player.kitchen, media_player.snug and media_player.echo_show_1, with the
original Spotify control still available. Its label is Show controls for: this
shared helper changes the displayed controls only, not the playback destination.
Kiosk's native Now Playing still refers to its locally selected player, not this
dashboard helper. Kitchen favourites always plays on the original Kitchen Sonos
entity. Original Sonos entities used by CrowPanel remain unchanged.

The right-hand Echo media card offers a native Recently played dropdown with
up to five album, playlist or radio station titles from the shared echo panels
account. Selecting one starts ordinary playback on the selected speaker. The
selection is retained by URI, so changes in history order do not change its
meaning. A small
command-line sensor polls Music Assistant's supported history API once a minute,
reusing the existing Home Assistant integration token without copying secrets.
Replay uses music_assistant.play_media with username echo panels so history
continues to be attributed to that account. Playback initiated as abhi has its
own history and is not included. This replaces only the Echo's Sonos favourites
dropdown; the original Sonos favourite helper and CrowPanel remain intact.
If Spotify is selected rather than a speaker, replay asks for an actual Music
Assistant destination instead of silently choosing one.

Start mix from selected music is a separate action, not a sticky mode. It uses
MA's native radio_playlist://playlist/<seed-uri> dynamic source; ordinary radio
streams remain ordinary streams. An amber native progress tile replaces the
action while work is in progress, and the status reports errors after it ends.
Starts are nonblocking and single-flight, so repeated taps do not queue more
requests. Spotify similar-track
requests still use MA's shared Spotify session, not the personal Client ID, so
mix generation may be throttled even when ordinary playback is responsive.

Recent-item starts automatically stop other Music Assistant players using the
same Spotify provider instance before starting the new selection. The history
reader resolves library source mappings locally; the playback script only stops
matching Spotify sessions, waits for stop and briefly allows session cleanup.
Ordinary albums/playlists are preflighted (with a 25-second timeout) before
stopping the previous player. This primes container metadata, not the audio
stream, so it cannot guarantee playback success. Native dynamic mixes do not
offer a dry-run API and are not preflighted; recommendation throttling can still
leave a gap when switching speakers. Progress remains visible during that wait.
Histories remain separated by Music Assistant user. This is a dashboard action,
not a global change to Music Assistant: direct starts/resumes from its own web
interface or other apps are not intercepted. Moving the existing track/queue
is different from starting a newly selected item and uses MA's native transfer
queue action.

Kiosk's Music Assistant URL/token can be shared by the fleet profile; player
source and Sendspin client identity remain local to each device. Verify the
second Echo's local receiver when it comes online.
