# Echo native dropdown sizing

## Camera alerts respect screen-off sleep

Automatic camera views and detection notifications require the enrolled Show's
`light.echo_show_N_screen` entity to be explicitly `on`. A hardware-button sleep
reports `off`, so neither path wakes it or plays an alert. Missing/unavailable
screen state also suppresses alerts. The normal screensaver on a lit display
still permits alerts; guest-mode restrictions remain in place.

The camera controller rechecks after preparing sources/snapshots and no longer
issues `screenOn`. Notifications recheck immediately before delivery. This is a
shared event-handler rule for all enrolled Shows, with no per-device settings or
additional polling. Screen-off from any other source is treated the same way as
hardware sleep; no separate physical-button latch is exposed to these handlers.

## Per-Show screensaver motion settings

The fleet leader's Default and Echo Shows profiles exclude these native keys:
`motion.use_entity`, `motion.entity`, `screensaver.dismiss_on_motion`,
`screensaver.dismiss_on_motion_screen_off_only`, and
`screensaver.postpone_on_motion`. Keep those exclusions when editing profiles
or enrolling another Show: each room needs its own motion source and wake policy.
Other screensaver appearance and sunrise/sunset scheduling remain fleet-shared.
Use native `fleetSetProfile` to update exclusions: patching the raw
`fleet.profiles` setting changes storage but does not reload the running fleet
manager's profiles until restart. Verify with an actual targeted fleet sync.
Offline followers are protected by the leader's exclusions on subsequent syncs;
their local profile definitions do not control what the leader sends.

Ground Floor Hall - Echo Show uses the Hatch sensor
`binary_sensor.hue_motion_sensor_2_motion` via Kiosk Satellite's native external
motion setting. Motion dismisses the screensaver and postpones it while detected.
This uses a Home Assistant entity subscription, not camera-based detection.
The other Shows' motion settings are unchanged. Per-device rollback snapshots
are stored privately in `/config/echo-guest/echo_show_N-before-local-motion.json`.

## Owner overview height and YAML cache

The owner overview's clock/weather/player row is bounded to two Sections rows
(currently 120 CSS pixels), independent of window width. The nested grid uses
`minmax(0, 1fr)` and the clock's blank SVG is positioned absolutely so its image
aspect ratio cannot grow the row into the status tiles below.

Home Assistant caches YAML dashboards using the main dashboard file's mtime;
an included file's update may not invalidate that cache. After changing
`dashboards/echo-owner-home-section.yaml`, also update the main runtime
`config/echo-dashboard.yaml` (or explicitly force-refresh its Lovelace config)
before refreshing the browsers. Check the live card's `_config`, not only the
source file, to verify deployment.

Verified on both Echo browsers at native width and with the top grid temporarily
widened to 1900 CSS pixels and synchronously restored: the old live layout grew
to 263px, whereas the deployed bounded layout kept all three native cards at
120px. No playback, light or other service call is used for the layout probe.

## Echo forecast horizons

Owner and guest home forecast cards show 12 hourly slots with native horizontal
scrolling and unchanged tile sizes. The weather pane's upper-right card shows
seven daily forecasts; its lower graph remains the next 24 hours.
`packages/echo_weather.py` requests daily conditions, highs/lows, precipitation
and rain probability in the existing half-hourly Open-Meteo request. The template
weather entity supplies both hourly and daily forecasts from that one cached
response; no additional polling service or custom weather card is required.

## Native dropdown sizing

The owner and six guest media panes also use native volume rows: a labelled
tile, volume-down button, stock volume slider and volume-up button, grouped
under card-mod's existing `mod-card` wrapper. The slider's extra mute/speaker
button is disabled; its duplicate title/icon are hidden locally. Buttons call
the same player's `media_player.volume_down` / `volume_up` actions. No new
JavaScript resource, polling or player-selection helper is introduced. Keep
the 140px label allocation, 44px square step buttons and explicit 24px icons
when editing the compact row. Owner/guest routing is covered by
`test_echo_media_layout.py`.
The label tile uses native `state_content: volume_level`, which HA formats as
a percentage. Square button height is explicitly bounded to override the
compact theme's default 56px card height.
Guest universal players map `volume_set`, `volume_up` and `volume_down` to a
short native HA script (`echo_show_N_guest_volume`), not the Python/MA music
command. Each script has a fixed native ESPHome `number.*_media_volume` target
and checks that its own guest mode is on and the entity is numeric. Set values
must be 0–1; steps use the current native level, change by five percentage points
and clamp to 0–100. The universal player's volume feedback also reads this native
number. Master, intercom and assistant volume are untouched. Mute and playback
commands retain the existing restricted music path. No extra daemon or polling.
Reload `script`, `template` and `universal` after editing these mappings; no HA
restart or playback restart is required. Verified on Kitchen guest radio:
41% → 36% → 41%, confirmed state changes in approximately 57ms and 56ms,
respectively, with playback continuous. The previous per-command Python import
alone took around 1.1 seconds on the Pi. The older restricted MA volume actions
remain supported for compatibility but are no longer called by these controls.

`echo-select-row.js` keeps Home Assistant's native select, label, icon and menu,
but bounds the selected-value field to the available row width. Long names
are displayed with an ellipsis; the underlying option and music URI are unchanged.
Both the speaker and recent-music rows use the same sizing wrapper, ensuring
identical edges regardless of the selected text. The module explicitly loads
the native frontend components it reuses through Home Assistant's card helpers.

Deployment:

1. Copy `echo-select-row.js` to `config/www/echo-select-row.js`.
2. Register `/local/echo-select-row.js?v=5` as a JavaScript module under
   Home Assistant dashboard resources.
3. Use `type: custom:echo-select-row` on both selector entity rows.
4. Reload the Echo dashboard. Bump the resource version after script changes.

No third-party card library or global frontend override is involved. The two
small shadow-root style rules target HA's current native select trigger; check
them after major frontend updates. To revert the sizing change, remove the
custom `type` from that row (then unregister the resource if unused).

Recent labels are generated by `packages/echo_recent_music.py`. Ordinary names
have no numbering; duplicate names receive a media-type suffix and, only when
still ambiguous, a short stable URI digest. Selection resolves the label to the
original URI rather than relying on the item's position in the history list.

Verified on the actual 960×480 Echo display with a 100-character temporary
selection: both fields remained aligned and the long name used an ellipsis.
The test changes only the displayed HA state, never invokes playback, and
restores the original state afterward.

## Room-aware Lighting

`echo-lighting-card.js` is a small room-selection shell around stock HA tile and
scene-button cards. It reads the area, device and entity registries once when
loaded; lights use entity-area overrides before their device's assigned area.
Reload after changing room assignments or adding lights. Screen backlight
entities are explicitly excluded, as are hidden/disabled/config entities.

- Owner view: browser-local room selection, starting in the Echo's HA area.
  Other browsers start with the first room that has lights. Changing the room
  changes only the displayed controls, never the lights or another panel.
- Guest view: explicit stable HA device ID, no room selector, no fallback to a
  different area if the Echo is unassigned. This is trusted-guest UI locking,
  not an HA authorization boundary; the existing guest HA session is unchanged.
- Native light tiles expose brightness/warmth according to supported modes;
  the tile opens native more-info for colour/effects. Compact scene shortcuts
  call HA's standard `scene.turn_on` service. All-on/off excludes duplicate
  group-plus-bulb commands.
- Lighting is the second view in owner and both guest dashboards. The shared
  owner view is included by the live `config/echo-dashboard.yaml`.

Deploy the JS to `config/www/echo-lighting-card.js` and register the module resource
`/local/echo-lighting-card.js?v=11`. Owner defaults use Kiosk Satellite's native
`getDeviceInfo()` bridge and match its device name to the HA ESPHome device's
display name. Keep those names consistent, as with normal Echo enrollment. This
needs no per-Echo injected JavaScript, shared helper, credential or fleet override.
Guest views use their explicit stable HA device IDs and ignore the native name.
An experimental localStorage injection was removed after fleet sync testing;
the native identity lookup replaces it entirely.

Colour mode hides the white-temperature slider and exposes an explicit compact
“Switch to white light” button. This selects 3000 K (clamped to the light's
supported range) without sending a brightness change. Returning to white mode
restores the native temperature slider immediately from HA state updates.
Only the affected native tile is reconfigured, not the room selector or pane.

Individual lights occupy a two-column left-hand grid (two-thirds); a sticky
two-column scene grid uses the right-hand third. Compact icon-over-label buttons keep five
Study favourites visible at 960×480. On narrow phones, the scenes move above
the light controls rather than beneath them. Room-wide on/off stays in the header;
there is no duplicate Hue-group tile. An unused scene's `unknown` state merely
means it has no last-activated timestamp, so it remains usable.

## Sonos room migration (11 October 2026)

Kitchen is now the Era 100 SL (`RINCON_74CA60ACE5F401400`): Music Assistant
entity `media_player.kitchen` and native Sonos entity `media_player.kitchen_kitchen`.
The previous Play:1 (`RINCON_949F3EF5FFC201400`) is Hall, using
`media_player.hall` and `media_player.hall_sonos`, assigned to the HA Hall area
(`hallway`). Names are also set in Music Assistant. Registry changes preserve
Kitchen dashboard, favourites, artwork automation and CrowPanel firmware
references; no CrowPanel flash is required. Kitchen remains the Echo default.

Both speakers were verified available without starting new playback. The Hall
speaker's existing playback was left running. Sonos discovery was reloaded to
refresh cached group-member entity IDs after the registry renames.

## Weather Mood clock contrast across the fleet

`packages/echo_weather_contrast.yaml` runs one HA automation backed by
`echo_weather_contrast.py`. It changes the enrolled Master Bedroom fleet
leader's native `screensaver.weather_clock_color` and `screensaver.weather_bar_color`;
the Echo Shows profile shares those settings. New followers on that profile
need no separate contrast automation.

Cloudy, fog, windy-variant and exceptional use charcoal (`40,40,40`) only while
`sun.sun` is `above_horizon`. All other scenes and night use near
white (`250,250,250`). Snowy and partly cloudy are deliberately left white.
Clock, weather-chip and widget text shadows are disabled for charcoal text and
enabled for light text, avoiding a muddy dark halo around dark letters. Clock
and weather-chip shadow settings travel through the fleet with their colours.
The helper reads the leader's configured weather entity and checks its stable
identity and fleet-sharing profile before writing. It updates only if the colour
changed. Weather changes, sunrise/sunset state transitions, HA startup and a five-minute
retry trigger the rule. No plugins, screenshots or continuous rendering work.

HA passes the weather, sun and remote-admin sensor states as a base64-encoded
JSON snapshot to the helper; it does not read HA's private authentication store
or mint an owner access token. Device administration tokens remain in the
existing private enrollment registry. Offline devices are skipped and retried on
the next scheduled run, including when the fleet leader is offline. Four-second
request timeouts keep offline retries within HA shell commands' 60-second limit.
Authentication, identity and settings-validation failures still report errors.

The 2026-10-18 dusk incident exposed the old rule's incorrect -6° boundary:
Kiosk's base scene already switches to night when `sun.sun` becomes
`below_horizon`; +/-6° only governs the twilight tint. Sunset at 18:07:58 BST
left charcoal text until the old rule switched white at 18:40. The rule now
uses the same sun state as Kiosk, including at dawn, rather than waiting for
the end of civil twilight. A valid sun state takes precedence over elevation;
missing/invalid data defaults to light text unless usable positive elevation
indicates daylight. Regression tests cover dusk/dawn and invalid solar data.

There is intentionally no direct follower fallback for clock or weather-chip
colours. Fleet sync waits until
followers match the leader's app version; Study was 2026.10.8 versus the leader's
2026.10.21 at deployment. Updating Study will let native fleet sync resume.
Per-device screensaver enable, brightness and guest settings remain unchanged.

Since 24 October 2026, the native fleet-shared schedule uses a plain digital
clock on black from sunset to sunrise, then Weather Mood during daylight.
`echo_solar_schedule.yaml` / `echo_solar_schedule.py` update the leader at HA
startup and at five minutes past each hour (00:05 refresh plus hourly outage
retries). Astral uses HA's latitude, longitude, elevation and time zone, the
same inputs as its Sun integration. Sunrise rounds up and sunset down to the
native scheduler's minute precision. The helper verifies the leader's stable
identity, fleet profile and resulting settings, and writes only changed
values. The Shows keep their last native times during outages; no follower
fallback writes or continuously running service are added. Seasonal changes
and DST are recalculated each local day. Invalid data leaves the previous
schedule intact. This avoids Weather Mood's 06:00 day fallback during
reconnects before winter sunrise. It is a workaround, not an upstream fix;
daytime reconnects before 06:00 in summer can still expose that app fallback.
Each Show's enable switch remains local (Study was disabled at deployment).
Clock ambient night recolouring is disabled for a stable white-on-black face;
brightness, widgets and weather preferences are otherwise retained. The widget
contrast helper honours the schedule, keeping clock widgets white even after
sunrise while the plain clock remains active. To override the schedule manually,
first disable `automation.echo_shows_sunrise_sunset_screensaver_schedule` so it
does not restore the solar times. The previous fixed schedule is backed up in
`/config/echo-guest/solar-schedule-before.json`; the earlier pre-schedule clock
settings are in `/config/echo-guest/night-schedule-before-20261024.json`.

Weather Mood troubleshooting (15 October 2026, Kiosk Satellite 2026.10.23):
the Bedroom device showed a clear sky while its own weather chip said Cloudy;
the Study device, entity, app version, preview flags and renderer settings
matched. Contrast was correctly dark for Cloudy. A screensaver stop/start did
not help; an identity-verified native `restartApp` restored clouds without
changing weather/contrast settings. Shader programs and adaptive quality are
process-cached, so a new screensaver alone does not reset all rendering state.
This implicates app-local renderer/cache state, but no logged shader exception
identified the exact defect. Do not compensate by changing text colours or
adding periodic app restarts. If it recurs, collect both app logs and Android
logcat before resetting, and investigate upstream rendering/context recovery.
Widget configurations stay excluded from fleet sync because their music entity
IDs differ. The same rule enumerates the private normal-enrolment registry and
updates only each widget's `config.color`, preserving its entity, position,
size and font. This is not a fallback for fleet-shared settings. Non-Weather-Mood
screensavers keep light widgets, and active weather previews are left alone.
New enrolled Echos need no new automation; their registry entry supplies access
as it already does for guest-mode setup. To disable, turn off
`automation.echo_shows_weather_clock_fleet_contrast` and restore the leader's
Weather Mood colours and each local widget colour to `250,250,250`.

## Climate chart sizing and extrema

The live owner dashboard's climate ApexCharts card uses `section_mode: true`
and responsive `apex_config.chart.width: 100%`. Its card-mod style keeps the
initial graph inside the grid allocation rather than drawing at the section's
full width and correcting itself later:

```yaml
card_mod:
  style: |
    :host { min-width: 0; }
    ha-card { width: 100%; min-width: 0; overflow: hidden; }
    #graph { width: 100%; min-width: 0; }
```

The Room series uses `float_precision: 1` and `show.extremas: true` for native
minimum/maximum point labels over the displayed 24 hours. Other series are not
labelled. Preserve the shared tooltip, axis grid and existing legend spacing.
Tested on Study Echo on 5 October 2026: rendered chart width remained 510 CSS px
through loading on repeated navigation, rather than initially 748 then 510 px.
This is responsive sizing, not a hardcoded Echo-width override.

The climate card's loading label uses native `noData` centre/middle alignment,
14px text and `offsetY: -16`, cancelling ApexCharts' font-size-plus-two baseline
offset. `.apexcharts-text-nodata` uses `text-anchor: middle` and
`dominant-baseline: central` to centre the text itself. This affects only the
loading/empty-state label, not axes, data labels, the legend or graph geometry.

The shared `dashboards/echo-weather-view.yaml` enables `section_mode: true`,
`apex_config.chart.width: 100%` and `redrawOnParentResize: false`. The redundant
parent-resize redraw initially expanded the chart from 748 to 770 CSS px on
the Echo. Disabling that redraw keeps it at 770 px from the outset on repeated
navigation; normal window-resize handling stays enabled. No card-mod sizing
override is needed for the weather card. The forecast Temperature
series uses native extrema labels (one decimal place) for the next 24 hours;
daylight and rain series remain unlabelled. This shared view is used by owner
and guest dashboards. The existing 140 px plot height is preserved.

Weather and Climate wrap their unchanged ApexCharts configurations in `echo-loading-card`
(resource v3). This paints a small, whole-card-centred loading spinner before mounting
the chart across two animation frames and a task boundary. A short-lived
MutationObserver hands over once the native spinner stops and plotted paths
exist; a 12-second bound reveals native errors/empty states. Navigation cancels
all scheduled work and resets feedback for a repeat visit. No extra data
requests or background polling are introduced. This makes startup explicit;
the Echo can still stall during ApexCharts' synchronous SVG construction.
Climate uses “Loading temperature…” and its existing 16-column, 3-row footprint.
The inner chart stays laid out but invisible until ready, so a mispositioned
first-load SVG message cannot show through the themed loader. Climate's chart
configuration is in `dashboards/echo-climate-graph.yaml`; the wrapper is used on
each fresh visit, not just on the first uncached history request.

## Echo Frosted Glass theme

Current theme: iOS Themes v3.0.3, using the blue-red background and adaptive
light/dark palettes. Build with `build_echo_theme.py --style ios`. The shared
`kiosk` profile selects `echo_show_compact`, so the header and panes use the
same theme. The bundled wallpaper is served locally from `/local/ios-themes/`.
Frosted Glass remains installed; rebuild with `--style frosted` to switch back.
Use `--style ios --background dark-blue` to return to the previous background.
Both styles retain the original Echo layout variables. The details below
describe the previous Frosted Glass setup.

Frosted Glass v1.4 and card-mod v4.2.1 are installed through HACS. All owner
and guest Echo views retain their existing `echo_show_compact` theme name.
`build_echo_theme.py` derives that theme from the installed adaptive Frosted
Glass theme, adding the original 8 px row/column gaps and 750 px section width.
This keeps both Echo Shows (and future panels using these views) consistent
without per-device theme settings. It follows the existing light/dark mode.
The shared Home Assistant `kiosk` user's profile also selects `Frosted Glass`
through HA's native theme preference. This themes the navigation header, which
sits outside the per-view `echo_show_compact` scope. Light/dark selection and
Kiosk Satellite's existing scheduling remain unchanged.

After updating Frosted Glass through HACS, copy `build_echo_theme.py` into the
Home Assistant container and run it, then call `frontend.reload_themes`.
Refresh the kiosks to load any changed styling-engine resources. The upstream
theme files are not edited. To revert, replace `echo_show_compact` with just
the three layout variables above and reload themes.

## Native-looking jukebox search and queue

### Native owner-mode browse button (25 October 2026)

The shared owner media pane now includes
`dashboards/echo-owner-music-browse-button.yaml`. A normal tap opens the installed
Kiosk Satellite 2026.10.40 **Music Library** through `ks://music-library`, not the
older `ks://music-assistant` web overlay. The link targets the device displaying
the dashboard, so it needs no per-Echo entity or address and works on future
fleet members with the same feature. Its native speaker selector follows the
Kiosk player selection; it is **not** synchronized to HA's shared speaker
dropdown. The native UI supports search and queue actions itself.

Hold the button to open the previous `/echo-show/music-search` subview. That
subview, the custom search/queue bridge and all queue buttons remain intact.
Rollback only requires changing this button's tap action back to navigation
to that path. No package uninstall, account change or service restart is needed.

Guests deliberately retain their existing restricted search. The native
library can also browse the broad HA account and direct Sonos sources; changing
only its MA token is therefore insufficient to preserve the current guest
policy. Guest transitions hide an open library and set
`kiosk.allow_music_library: false`, removing the drawer entry. This setting is
excluded from **all** fleet profiles, and existing private owner snapshots were
backfilled so exiting guest mode restores the original allowed state. Like the
rest of guest mode, this is trusted-guest UI protection, not a backend security
boundary against arbitrary dashboard links. No guest native-library link is
provided. Owner/guest transitions and the native deep link were tested without
starting or interrupting music playback.

Guest home uses an 8/16 top-row split. Under the weather, the right-hand area
splits into an 11-column native Now Playing card and a 5-column music library
rail, both retaining the lighting tile's full height. The rail uses the existing
`echo-jukebox-card` in `mode: library` (resource v12): current track/state and a
scrollable approved-library list, without a header or footer consuming height.
For radio, the current item uses the station name from MA's album metadata
(matched against known library/recent radio items), rather than broadcast song
or programme metadata. Progress updates the existing Now playing caption,
not a separate header. Choosing a library item calls the same restricted guest
selector as the Media pane. It only reacts
to existing HA catalog/player updates, with no extra queue polling.
Clock sits above a compact room-locked `echo-lighting-card` on the left.
Compact lighting reuses the full pane's
area assignment and group/bulb deduplication, with a compact room/status icon
header, All on/All off, an all-room dimmer and a link to the full lighting
controls. The dimmer targets available dimmable lights only, preserves their
colour/white settings, sends one command on release, and turns those lights
off at zero. Turning it up also turns those dimmable lights on. Empty/non-dimmable
rooms have a disabled slider, and never fall back to another room. The full
lighting pane is unchanged. Lighting module resource: v19.

Owner Home places the selected speaker's native album-art media-control card
in its top row, with a 3/3/4 split on a ten-column grid. Its 40% player starts
exactly at the fourth of the five status columns below (including shared gaps).
The clock's date/time group is vertically centred in the same 120px row.
The tracked
section is `echo-owner-home-section.yaml`. A navigation wrapper with
`compact_media: true` tightens only this player's spacing and 44px controls to
fit its 120px row; the seek bar is omitted here. Native playback services and
artwork remain unchanged. Recent detections moved unchanged to
the end of Cameras (`echo-recent-detections-card.yaml`). The former full-width
playback row is a compact horizontal lighting strip: room status, All on/off,
and the acknowledgement-safe dimmer, plus Lighting controls navigation.
`room_only: true` resolves this Echo's native HA device area and never falls
back to an unrelated room; owners can still change rooms in the full pane.
Native tablet registration is preferred over MA's identically named speaker
device. Browsers without tablet identity show disabled, unassigned controls.
After dimming, the compact slider holds the requested position until all
target lights acknowledge it (with a 1% rounding tolerance), avoiding an old
state flashing after the service returns. Errors roll back immediately; an
eight-second bound restores the reported level if acknowledgement never comes.
Room changes, on/off actions and card removal cancel any pending display state.
Guest Home Now Playing cards use the native media card's default inner padding.
Navigation module resource: v9. Optional `entity_selector`/`player_entities`
updates a single native player's entity from a fixed mapping, avoiding hidden
conditional cards occupying slots in nested grids.
With `playback_feedback: true`, native playback
service calls temporarily update the card title (starting, pausing, changing
track). Reported player state confirms completion; a ten-second timeout or
service error briefly reports failure before restoring the normal title.
No extra polling, playback scripts or tile height changes are involved.
Pause feedback also accepts `idle`/`off`: live radio can stop instead of entering
`paused`. Play resumes the live stream rather than its previous position.
The room dimmer stretches to the full inner
tile width, with its percentage before the slider. This moves the off-position
thumb away from Kiosk Satellite's left-edge swipe gesture zone.

The media composition is 12 columns of artwork/volume, 7 of queue preview,
and 5 of compact native selectors/status. The queue is four rows tall, leaving
the fifth row for five equal icon actions under the queue and selector rail.
`compact: true` on the two media selector rows omits their decorative row icon;
other uses of `echo-select-row`, including mode/status selectors, are unchanged.
The owner's Autoplay button uses native state colouring from
`binary_sensor.echo_endless_mix_active`, now derived from the selected queue's
actual `autoplay_enabled` flag. Historical entity/script IDs are retained to
preserve existing references, but the old replacement-mix action is removed.
`script.echo_start_queue_mix` now toggles the live queue using MA's native
`player_queues/autoplay` command; it never plays, pauses, replaces, or shuffles
the queue. The recent selector is not involved. The busy indicator shows
“Updating autoplay…” until acknowledgement, with no interruption confirmation.
The existing history poll carries the real Autoplay state; no poller was added.

`binary_sensor.echo_mix_available` excludes live radio, unknown queue state and
legacy dynamic mixes. A disabled button explains the limitation when tapped.
Dynamic mixes retain MA's native shuffle lock; use **Play selection** once to
start the chosen item normally rather than silently rebuilding a running mix.
Ordinary Autoplay does not lock shuffle. Turning it off prevents future refills
but leaves already-queued tracks intact. Continuation follows MA's existing
global/per-queue Autoplay mode (Settings → System → Player Queues), not a forced
global change. Guest music and permissions are unchanged.

Automatic camera detection stills retry missing snapshots within the popup's
lifetime (four attempts with short backoff, two-second HTTP bounds). If no
snapshot is ready, the same review's authenticated thumbnail is used until a
full snapshot becomes available. Initial retrieval does not depend on MQTT
subscription success. Files remain private and are cleared when the popup
closes; Frigate retains person snapshots for one day to cover short tracks.

`echo-jukebox-card.js` provides a compact queue preview and dedicated search/
queue subviews for owner and guest dashboards. Search runs on submit, not on
each keystroke. Results remain browser-local rather than shared HA helper
state. Buttons mean Play now (replace queue), Next (insert after the current
track), and Add (append). Album/playlist results expand through MA's supported
`player_queues/play_media` action; no scraping or additional service is used.
Full queue subviews enable `editable: true`, adding a remove button to upcoming
items. Removal uses MA's stable queue-item ID (not a shifting row index),
revalidates the selected speaker/active queue and current track server-side,
and keeps guest actions pinned to their own player. The compact media preview
remains read-only; removal never deliberately stops the current track.

`packages/echo_jukebox.yaml` exposes a response-returning HA script backed by
`echo_jukebox.py`. Owner playback resolves the existing selected speaker from
HA, guards against stale speaker selection, and preserves the Spotify
handover/preflight behaviour. Guest requests use their existing restricted MA
token, require guest mode, pin the queue to their configured Echo, and validate
the concrete local/radio provider again before enqueueing (never accepting an
arbitrary URL or caller-supplied output). Like the existing guest dashboards,
this is trusted-guest UI policy, not isolation from the shared HA kiosk login.

Queue reads are bounded to 60 items from the current position, update every
15 seconds only while the card is mounted and the page visible, and skip the
native screensaver when its JS API is available. Search never stops playback;
Next/Add leave the current track playing. Native mix/shuffle, recent selectors,
volume controls and the CrowPanel remain unchanged. Register
`/local/echo-jukebox-card.js?v=6` as a module resource after copying the file
into `config/www`. Run `test_echo_jukebox.py` for label/URI/guest-boundary tests.

## Person-triggered camera views

`packages/echo_camera_auto_view.yaml` adds one persisted, initially-off toggle
per camera, shared by both Echos and shown once on the owner Alerts pane.
These are independent of the shared notification and sound
switches; guest mode always suppresses automatic camera viewing.

New Frigate `frigate/reviews` person detections (including an update that first
adds a person to an existing review) invoke `echo_camera_auto_view.py`. It uses
the existing private Kiosk enrollment and HA-discovered admin URLs, validates
device identity, and opens the same native camera view as the dashboard tile.
Automatic views use `echo_silent_*` video-only aliases of the existing Echo
restreams. No extra encoding or direct camera connection is introduced.
The controller provisions separate native “Automatic (silent)” views as
needed; manual dashboard views, notification links, music and intercom retain
their existing audio settings. No device-wide mute setting is changed.

The native overlay closes after 15 seconds, leaving the original dashboard
underneath. Users can dismiss it earlier with the native close/back control.
There is a two-minute cooldown per camera per Echo and a per-device lock, so
duplicate/concurrent events cannot repeatedly take over the screen. Existing
manual camera views, full-screen Now Playing and intercom screens are protected.
It does not stop music or send an additional notification/chime. While an
automatic view is open, state is checked every three seconds; changing to
another view or dismissing it cancels the automatic return. Turning its toggle
off or entering guest mode also ends it. Intercom defers automatic dismissal.

Private leases allow the minute/startup recovery automation to close stranded
automatic views after an interrupted HA action. At rest, it only reads local
lease files: no camera/device polling. Missing native safety state fails closed.
Run `python3 -m unittest discover -s HomeAssistant/tests -p
'test_echo_camera_auto_view.py'` for non-mutating policy tests.

### Automatic live + detection snapshot views (2026-10-15)

Credential correction, 27 October: `cameraGetConfig` deliberately omits server
passwords and returns only `passwordSet`. It must not be used as a cloning
template. The provisioner now reads the authenticated full `config/export`,
preserves its private server credentials, and rejects redacted templates.
Secrets remain outside Git and are not printed.

For the four 25 October enrollments, `echo_camera_auth_repair.py` maintains a
one-off private queue. Kitchen was repaired while online; Ground Floor Hall,
Guest Double Bedroom and Second Floor Green Bedroom are deferred until their
remote-admin sensors reconnect. The event-driven HA package retries only
pending devices, verifies their stable identities and matching server
address/user, and tests the source credential before repairing an absent
password through `cameraPutServer`. Existing passwords, views and permissions
are preserved. Successful read-back removes a device from the queue; when the
queue is empty its temporary credential copy is removed and future triggers
are no-ops. No powered-off device is woken or modified, and no polling service
is added. This is a one-time repair, not ongoing credential synchronization.

The accepted two-pane layout is provisioned on **both Echo Shows for all six
cameras**. Existing shared per-camera auto-view toggles still determine which
cameras open (currently Snug only). The private
`/config/echo-guest/auto-camera/snapshots/trial.json` v2 manifest enables it.
Manual views, notification/sound toggles and recording remain unchanged.
Missing object IDs or a disabled/missing manifest retain the live-only path.
The manifest records a separately provisioned native two-pane view: silent
live video on the left and one HA Local File snapshot camera on the right.
Native camera-name badges label them “Snug · Live” and “Snug · Detection
snapshot”. No label is baked into the JPEG, preserving the full image.
HA entries are created using supported config flows, without restarting HA.
Each Echo owns a separate Local File camera under a private device-specific
directory, reused by that device's six alert views. Concurrent alerts on the
two devices cannot overwrite or clear each other's snapshot. The usual
per-device view lock still prevents two camera popups on the same Echo.
Setup verifies stable Kiosk identities and each device's private snapshot
source before activating its six views. `echo_camera_snapshot_setup.py setup`
is the idempotent deployment command; `status` verifies view mappings and
toggles, including snapshot ownership rather than just matching view IDs.

The `Echo Shows` fleet profile excludes **`camera.config`**: copying this raw
setting between devices also copies device-specific snapshot references and
can overwrite local dual views. All other fleet settings continue to sync.
The setup command drains a fleet sync before provisioning and uses the leader's
native camera definitions as a reusable template, rebinding snapshot sources
locally. After enrolling a new Show normally (including its guest helper and
private remote-admin registry entry) and assigning the `Echo Shows` profile:

```sh
docker exec homeassistant python /config/packages/echo_camera_snapshot_setup.py setup --device echo_show_3
docker exec homeassistant python /config/packages/echo_camera_snapshot_setup.py status
```

An empty new device receives the template automatically. To intentionally
propagate later shared camera-definition changes to existing devices, use
`setup --sync-template`; normal setup preserves existing manual views.
Native definitions and rollback backups containing credentials stay private.
Notification and automatic-view dispatch discover enrolled Shows from the
registry rather than maintaining a separate hardcoded device list.
Camera detection notifications and automatic views both require the target's
guest-mode helper to be explicitly off; unknown/unavailable helpers fail
closed. Entering guest mode dismisses existing camera overlays/notifications.
Intercom and other unrelated notifications are separate. Native camera
notifications self-dismiss after three seconds; the existing shared sound,
master and per-camera toggles still apply.

`echo_camera_snapshots.py` listens to `frigate/events` over an authenticated
HA WebSocket only during the popup. The review's tracked-object IDs restrict
capture; distinct best-frame updates are fetched through the existing Frigate
proxy with no crop and a person bounding box. Images retain their proportions,
bounded to 960×720, and replace one private JPEG file as better frames arrive.
The snapshot clears between events and on dismissal. Native contain-fit may
letterbox the panes; no part of the person is cut off to force a fill.
This is not pre-event footage.
Frigate retains person snapshots for one day so short-lived detections can
still populate the pane after tracking ends. Fetches retry briefly and can
fall back to the same review's thumbnail through the authenticated HA proxy.

HA suppresses identical MJPEG frames and Android Chromium displays the previous
multipart frame. During a popup only, the helper alternates an invisible JPEG
comment once per second for populated slots. This does not re-encode images;
it prevents a newly populated slot remaining blank. No idle service, polling,
extra camera connection or live-stream transcoder is installed. The original
15-second timeout, cooldown, manual/intercom safeguards and guest exclusions
remain. The live video is opened before snapshot collection starts.

Instant rollback on the Pi (next automatic view is live-only):

```sh
docker exec homeassistant python /config/packages/echo_camera_snapshot_setup.py disable
```

The setup tool's `enable` restores two-pane automatic views. Existing original
live-only views are preserved. The old single-device trial definitions are
retained dormant for rollback/reference; use the setup tool for production
controls, not the legacy trial tool's prepare/remove actions. Runtime manifest,
registry backup and images remain outside Git. No ongoing test containers or
new video encoders are needed. Tests cover per-device file isolation, v2
manifest selection/default-off behavior, fleet template rebinding and
fail-closed guest notification dispatch.

The original six-pane experiment used an existing 18-second Snug recording, five extracted
frames, and an isolated on-demand go2rtc/FFmpeg replay container capped at one
CPU/256 MB. All six tiles rendered and the preview closed automatically. The
temporary replay container, native replay source/server/view were removed
afterwards; none is required for real alerts. Fixture scripts live in `tests/`.
This validates rendering, not a fresh real-world best-frame delivery sequence.
`last-session.json` privately records how many snapshots the latest real popup
received. Tests cover scope/default-off, bounded storage, deduplication, object
filtering, cancellation, and idempotent native view provisioning.

A subsequent end-to-end trial (`tests/snapshot-frigate-trial.yaml` and
`run_snapshot_detection_replay.py`) replayed the recording through a disposable
Frigate 0.17.2 CPU detector (1.5 CPU / 1536 MB cap). The isolated MQTT prefix
`frigate/echo_snapshot_trial` is inside the existing Frigate user's ACL, but does
not trigger production review automations. Test recording was enabled solely
to generate actual reviews, with all media in bounded tmpfs. Process-local
routing selected the temporary replay view, event topic and snapshot API for
Bedroom only; the production manifest and streams were never replaced.
An actual person review triggered the normal controller, one distinct cropped
snapshot appeared, and dismissal completed. Four slots remained empty: best
snapshots are not a guaranteed five-image sequence. The fixed 2:1 crop can also
trim the person's head from a tight object crop. The disposable container and
native replay items were removed afterwards; originals were unaffected.

Following that result the trial was reduced to two equal panes with no image
cropping, and the snapshot follows subsequent best-frame updates instead of
accumulating a strip. The four unused trial sources and HA camera entries were
removed. The recorded-image/live-video preview helper also exercises this new
layout without changing the production streams.
# Echo status-tile tap policy

## Native kiosk toolbar bridge

`echo-native-kiosk.js` is registered as a module resource at
`/local/echo-native-kiosk.js?v=1`. It only acts when Kiosk Satellite's injected
API identifies itself and the path is `/echo-show` or `/echo-guest-show-N`.
It follows the native app's HA kiosk mode + Hide sidebar settings, emitting
Home Assistant's `hass-kiosk-mode` event so HA removes its own hamburger button
and editing/search actions, while retaining pane tabs. It restores the previous
flag on navigation outside the Echo dashboards or when those native settings
are disabled. Normal browsers are untouched.

The helper loads with the dashboard after reload/reboot. It uses one initial
native state read plus native-setting/navigation events: no CSS, polling,
MutationObserver, or HA state subscription. Existing Shows' saved owner snapshots
were aligned to sidebar-only kiosk mode so switching modes does not revert it;
new fleet enrollment explicitly uses the same setting. Guest mode already does.
Test with `tests/test_echo_native_kiosk.cjs`. To revert, remove the Lovelace
resource through HA's resource API/UI and reload; the helper also exposes
`window.__echoNativeKiosk.stop()` for immediate per-page rollback.

Kiosk exit PINs are intentionally cleared on this trusted household fleet
(2 November 2026). PINs remain excluded from native fleet sync, and new
enrollment explicitly starts without one. Guest-mode transitions do not require
an exit PIN; the guest dashboard/account restrictions remain, but anyone with
physical access can use the exit gesture to reach the full Kiosk settings menu.
This is a convenience mode, not a physical-access security boundary. At the
initial change, Shows 1–4 were cleared and verified; Shows 5–6 were offline and
still require clearing when reconnected.

Owner Home presence tiles (including both Cat safety variants) navigate to
`/echo-show/presence`; Vacuum/Mower summaries navigate to `/echo-show/overview`
(Equipment). Their icons use the same navigation. Weather links to Weather.
Read-only Equipment/Climate/Weather tiles do not open entity history. Owner and
guest tile/button actions are explicit, with accidental hold/double-tap history
disabled. Icon actions mirror body actions, including schedule confirmations.
Native editing dialogs for heating boost temperature and light colour/effects
remain intentionally available; existing graphs and playback controls are not
removed. `tests/test_echo_tap_policy.py` guards the shared policy.
## Taller landscape Echo layouts (Show 8 Gen 2)

The Show 5 baseline remains unchanged. Shared `echo-tall-*-style.yaml` includes
use card-mod's supported grid-section styling at a CSS viewport width of at
least 850px, height of at least 600px and aspect ratio no wider than 19:10.
This is based on the browser viewport, not the device name or physical pixels.
There are no resize polling loops or per-device layout settings.

Owner Home stacks a larger clock and a 112px forecast in the left third, with
artwork spanning the full top group in the right two-thirds. At 700px viewport
height and above, a native 12-hour hall-thermostat sensor graph appears below
the forecast. It uses hourly detail, adds no new integration or streaming feed,
and is gated by a native screen condition. This is the existing hall thermostat
sensor, not an assumed temperature sensor in the Show's room. Short screens
retain the original clock size and do not show the additional graph;
status and lighting rows remain compact. Guest Home expands the top row and
the lighting/player/library row together. Taller Media uses artwork on the
left, a wider queue on the upper right, selectors/status below that queue and
a compact bottom control row. Cameras use three columns. Weather and Climate
allocate spare height to their plots; the loader enables ApexCharts' native
100% chart height and parent resizing only at the taller-screen breakpoint.
Sparse equipment/settings/apps pages keep their natural control sizes.

Desktop preview: open `/echo-show/home`, hard-refresh the page to reload the
updated `echo-loading-card.js`, and set the browser's responsive viewport to
1280×800 at 100% zoom. Compare with 960×480. Test Home, Media, Weather, Climate
and Cameras. Guest dashboards use the same shared responsive rules.
Actual Show 8 display density will be checked during enrollment; its physical
1280×800 resolution need not equal its browser's CSS viewport dimensions.

The optional `tests/echo-layout-preview.html` is a credential-free grid geometry
fixture using the real style includes, not a screenshot of Home Assistant.
Its `compact=1` query option reproduces Lit's initial no-whitespace styleMap
attributes. Media placement must work with both initial and browser-normalized
style attributes; testing only `style.setProperty()` misses first-render bugs.
On the taller owner Media view, the embedded queue exposes the existing remove
action for non-current items (`editable_on_tall`). Playback status has a labelled
native Browse music button beneath it, while the bottom row contains only Play,
Mix and Shuffle in equal-width slots. Compact Show 5 browse/queue buttons and
the separate editable queue page remain available as before.
Queue rows now include lazy-loaded album thumbnails (with an icon fallback),
Play Next, move up/down and remove. Play Next moves the existing item immediately
after the current track without interrupting playback or creating a duplicate.
This uses an explicit relative move, not MA's zero-shift shortcut (which can
silently do nothing for idle queues with a committed current item). If the next
track is already buffered, report that limitation rather than claim it moved.
Narrow queues arrange the four action buttons in two columns. Current-track and
boundary actions remain protected. Edits return their confirmed queue snapshot
on the same Music Assistant connection; the affected row stays highlighted and
controls stay busy until that order is painted, avoiding a second client refresh.
Mounted queues also refresh immediately on selected-player track/transport/shuffle
changes and when an owner playlist-start operation finishes, rather than waiting
for the 15-second fallback timer. Playback-position ticks cause no extra requests.
The previous rows are temporarily dimmed and non-interactive with “Updating queue…”
until the fresh snapshot arrives; in-flight older snapshots are discarded.
Queue edits update the existing row in place before sending the request: other
action buttons visibly dim, the tapped action shows a spinner, and the artist
caption becomes the action status. A bounded paint opportunity precedes the
request, avoiding a full artwork/list rebuild before feedback is visible.
After tapping Home's Next up tile, the tile hides the skipped target immediately
and briefly rechecks the native queue (500 ms, at most eight retries) if HA still
reports that target as next. It shows “Updating next track…” instead of a stale
clickable track; only one skip command is sent. Normal background refresh remains
the fallback if upstream queue confirmation takes longer.
The stock Now Playing next/previous controls also signal the matching mounted
Next up/Queue cards when a command starts, returns and is confirmed by the player.
Old entries show an updating state during the command; a single 750 ms catch-up
read handles delayed queue events. Other selected speakers are unaffected.
Media-pane stock cards use the existing navigation/feedback wrapper in
`controls_only` mode: no navigation, replacement controls or playback service
changes. Owner dashboard strategy adds this wrapper; guest YAML declares it.

The registered jukebox module is `/local/echo-jukebox-card.js?v=20261128queue-edit`.
Increment the resource URL when deploying JavaScript updates: HA serves `/local`
assets with a 31-day cache lifetime. Updating the file without updating the URL
can leave browsers running an older class despite refreshed dashboard YAML.
Rollback: remove the section `card_mod.style` includes and `responsive_chart`
options. No entities, device settings, automations or music routing change.
# Show 8 home extras

TomTom is selected and its key is stored privately in runtime configuration.

**Panel Configuration → Travel → Starting point** is a shared, restorable
`input_text.echo_travel_origin` helper. It accepts precise `latitude, longitude`
or a `zone.*` entity; blank/unknown uses `zone.home`. Origin text is never sent
to Nominatim, so an address/postcode is intentionally not accepted in this field.
Changes refresh both routes after the normal three-second debounce. The backend
reads the helper directly, avoiding HA templates turning coordinate text into a
tuple. It is excluded from recorder history, and does not change Home's location
or track a phone. Routing-cache keys include the resolved origin and destination.
Run `python3 /home/abhi/Docker/HomeAssistant/tools/store-tomtom-key.py` interactively
on the Pi to store the Routing API key (hidden input, mode 0600, ignored runtime
directory). Select it with `echo_home_travel: {provider: tomtom}` in the package,
deploy the custom component and restart HA. Roll back with `provider: waze`.
`tomtom_key_file` can override `/config/echo-travel/tomtom-api-key`.
The TomTom adapter makes one summary-only request per route, returning both the
live ETA and explicit no-traffic baseline (`computeTravelTimeFor=all`). A 60-second
coalescing cache prevents duplicate callers, and quota/auth failures back off.
No automatic Waze fallback is used, avoiding a misleading traffic colour.
At two routes every five minutes this is 17,856 calls in a 31-day month, shared
by every dashboard; manual tests and startup/setting changes add some requests.

The same four-card home rail is also available on other owner screens at least
1200 CSS pixels wide and 780 high. It responds to window resizing; smaller
windows retain the previous layout. Desktop uses its existing shared speaker
selector and the dashboard music-search page for Browse; native devices retain
their independent speaker helpers and Kiosk Satellite's music browser. This
does not apply the Show 8's enlarged typography to other devices.

The Next up tile plays the displayed next track using native
`media_player.media_next_track`, after rechecking the queue item's ID. It will
refresh rather than skip a different item if the queue or selected speaker has
changed. Repeated taps are guarded while the action is pending.

Both embedded and full-page queue cards provide separate move-up, move-down
and remove buttons. Tap the track's text/icon area to jump directly to its
existing queue item (not to replace/rebuild the queue). Current-track controls
are disabled; moves cannot cross the current item or queue boundaries. Queue
mutations use stable item IDs, fresh neighbour validation and the existing
per-queue mutation lock, preserving guest speaker restrictions. The UI blocks
repeated actions while pending and discards older queue refreshes. MA may refuse
to move an already buffered item; that produces a clear error, without stopping
playback. `editable: false` hides the editing controls while leaving track jumps.

In the Waze rollback configuration, travel car icons compare live versus non-live Waze estimates for the same route
(matching name, street names and distance within 250 m). Amber means at least
5 minutes AND 20% added delay; red means at least 10 minutes AND 35%; green is
below those thresholds. This is an estimated delay comparison, not an official
Waze congestion rating, and can understate ordinary rush-hour congestion. TomTom
instead supplies an explicit no-traffic baseline for the same route. A missing or failed baseline leaves the icon neutral
without discarding the live ETA. One additional native Waze request per route
refresh obtains that comparison; geocoding still uses the persistent cache.

The owner strategy adds a Show 8-only four-card rail to the right of a square
now-playing card: **Next up**, native **Browse music**, and two travel slots.
The Show 5 and desktop home layouts are not changed.

Next up uses the built-in `music_assistant.get_queue` action and its `next_item`,
not an assumed second item from the queue list. It follows the Show's independent
speaker selector, polls only while mounted/awake every 15 seconds, and explicitly
shows live-radio/empty/unavailable states. It does not call the legacy jukebox
credential bridge. The Browse button uses `ks://music-library`.

Destinations can be edited at **Panel Configuration → Travel**, or by tapping
either home travel card. Each slot has a short name and an address, postcode or
zone entity. Blank addresses make no network requests. `echo_home_travel.yaml`
uses HA's native Waze response action every five minutes and shortly after an
address changes. Home is the origin, and arrival means leaving now. Stale,
unavailable and changed-destination results do not show a misleading ETA.
The two address helpers restore their values across restart; do not add `initial`.
Travel is gated by `input_boolean.echo_travel_enabled`, initially off. Enabling
it permits sending the Home coordinates and destination coordinates to TomTom
(or Waze only if that provider is explicitly selected for rollback).
Waze's native address lookup currently fails upstream (pywaze issue 119), so the
approved `echo_home_travel.resolve_destination` service resolves destination text
through OpenStreetMap Nominatim first. Home coordinates are never sent to
Nominatim. Zones and coordinate inputs bypass geocoding entirely. Successful
lookups persist in HA storage across restarts (hashed query keys, coordinates
only); failures are cached for 24 hours. There is no autocomplete and requests
are serialized at least 1.1 seconds apart. The cache is bounded to 128 entries.
The settings view supplies attribution and warns against confidential inputs.
To change provider without changing code, set `echo_home_travel.geocoding_url`
in the package; a Nominatim-compatible response is expected. See the
[Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/).

`custom_components/echo_home_travel` loads the native Waze action and provides
the cached destination resolver, allowing both slots to start blank without
fabricating dummy route entries. It contains no routing implementation,
credentials or extra Python dependencies. Deploy that directory to
`/config/custom_components/`.
Changing helpers/dependency configuration needs a HA restart; dashboard and
frontend changes only need a Show 8 web-cache refresh.
