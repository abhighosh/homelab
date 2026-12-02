# Echo Show guest mode implementation blueprint

Prepared 4 October 2026. Status: planning baseline, not deployed. This document
is the working specification for later implementation and further user refinement.
It is not a Home Assistant automation blueprint and must not be imported as one.

Guest mode should provide a small, attractive dashboard on each Echo, with local
music, weather, intercom and guest Wi-Fi. Heating access is configurable by the
owner. Easy deployment is a requirement: enrolling a third Echo must not mean
rebuilding its dashboard or manually repeating a long sequence of account setup.

## Agreed requirements

- Keep the existing owner dashboard and CrowPanel working.
- Guest mode is independent for each Echo and should survive device/server restarts.
- Some guests may adjust heating; others may not. Owners can change this simply.
- Everyone may use guest Wi-Fi and intercom.
- Add a Weather pane usable in both owner and guest modes.
- Guest music comes only from local files or approved free radio sources.
- Guest music plays only on the Echo being used, not Kitchen, Snug or another Echo.
- Guest playback must not consume the Spotify subscription or interrupt owner music.
- Prefer existing Home Assistant, Music Assistant and Kiosk Satellite facilities.
- No guest-mode implementation is authorised by creation of this document alone.

## Guest dashboard content

| Pane | Content | Access |
| --- | --- | --- |
| Home | Clock/date, compact weather, this Echo's now-playing summary | All guests |
| Weather | Hourly forecast graph, rain probability and conditions | Guests and owners |
| Music | Local albums/playlists, approved radio, playback, volume and shuffle | All guests, this Echo only |
| Climate | Allowed heating controls and/or hot-water boost, with status | Only when the relevant permission is granted |
| Intercom | Clearly named, approved destinations | All guests |
| Guest Wi-Fi | Existing network name and locally generated QR | All guests |

Hide cameras, detections, personal presence/location, vacuum/mower controls,
gaming-PC controls, application launcher and administration. Suppress camera
notification delivery to a guest-mode Echo, rather than merely hiding its
notification settings. Other owner devices must continue receiving their alerts.

The guest Music pane should retain the familiar artwork-led layout. Replace the
speaker selector with a fixed "This Echo" destination. Provide a concise music
selector or browsing route, independent recents, volume and ordinary shuffle.
Do not expose the Spotify app, Spotify recents, shared-speaker selection, owner
favourites or Spotify-backed endless mixes. Internet radio still needs internet;
local files should remain playable when internet access is unavailable.

## Owner controls and guest permissions

Proposed owner-only controls for each registered Echo:

- Guest mode enabled.
- Allow heating adjustment, initially off.
- Allow hot-water boost, initially off.
- Permitted heating temperature range, with owner-approved limits.
- Local speaker mapping, populated during enrollment rather than guest selection.

Changing these controls configures the current visitors without requiring a
separate Home Assistant account for every person. This is a device policy, not
automatic identification of the person standing in front of it.

The Climate pane can be absent, heating-only, hot-water-only or both. Keep heating
schedules, permanent overrides and heating boost out of the initial guest scope
unless the user requests them. Heating adjustment affects the shared household
thermostat; the UI must not imply independent room heating.

Validate permissions and temperature/duration limits in the action handler, not
only in card visibility. Restrict guest hot-water boosts to approved durations
and retain clear active-boost status and cancellation where permitted. Exact
temperature limits and boost durations remain decisions for the user.

Entering guest mode should require only an owner action. Leaving it or changing
permissions must be owner-controlled. Verify native Kiosk protection before
promising an on-device PIN implementation; an owner-only Home Assistant control
is the initial alternative. Guest controls must not offer a route to that control.

Initially disable voice assistance in guest mode unless its actions can obey the
same permissions. Hiding a climate pane does not stop a voice command from
adjusting heating. Check app links, overflow menus and intercom destinations for
equivalent bypasses.

## Music identity and deployment decision

Do not assume one manually configured Music Assistant account per Echo. First
choose the simplest architecture that actually enforces the local-output and
allowed-source rules. Independent guest recents can still need separate storage
even if authentication is shared.

Music Assistant 2.10.5 documentation supports per-user player and music-source
restrictions. Verify these with the deployed server and real Kiosk playback;
do not infer isolation from a username used solely to attribute listening history.

| Candidate | Deployment benefit | Condition for acceptance |
| --- | --- | --- |
| Shared restricted guest identity | One source policy and fewer credentials | Local output must be enforced beyond the dashboard, including native player/browse routes; one Echo must not control another |
| Automatically provisioned identity per Echo | Native account restrictions can isolate each receiver | Enrollment must create and bind the identity with minimal owner interaction; no lengthy per-device account/token workflow |

Reject a shared account if its native player selector exposes all other guest
Echos or permits cross-device commands. Reject UI-only filtering as enforcement.
If per-device identities are needed, automate creation, restrictions, secret
storage and retirement where the native API permits. If automation is not safely
supported, present the remaining manual steps and obtain agreement before
choosing that design. Do not introduce a second Music Assistant instance merely
to avoid investigating these options.

Verify provider restrictions also apply to merged library items, playback
fallbacks, existing queues and direct media URIs. A local copy of an album must
not silently cause playback through its Spotify mapping. Remove guest routes to
unrestricted Music Assistant or Spotify interfaces.

A native guest browser/player must use the restricted identity where applicable,
not retain the current owner/fleet credential. Determine how Kiosk can change
authentication with mode transitions before implementing that part. Fleet-shared
secrets must not unintentionally grant broader access than the device policy.

### Local music repository

Proposed location: `/srv/media/music` on the NAS OS SSD, separate from emulation
and Frigate recordings. Confirm filesystem placement and free space before use.
Mount the directory read-only into the existing Music Assistant container and add
its native local-files provider. No additional media-server container is needed.

Use consistently tagged files with album artwork and a small initial collection
of albums/playlists. Import only files the owner supplies or is entitled to use;
do not attempt to convert Spotify's offline downloads into a local collection.
Choose and verify a small set of free radio streams before exposing them to guests.
Define backups and the simple owner upload method for this directory.

Keep the source allowlist non-empty and validate it after source changes. Music
Assistant warns that removing all restricted sources can leave a user with access
to the entire library. Guest playback should fail closed if its allowed providers
are missing, rather than fall back to Spotify.

## Device enrollment and independent state

Use a stable Kiosk/HA device identity, not an IP address, browser width or a
guest-supplied speaker name. DHCP changes must not affect the mapping.

Maintain one small registry per device with its stable identity, display name,
native local player, guest policy and any required Music Assistant identity
reference. Keep tokens outside Git and outside readable dashboard helpers.

The existing `input_select.echo_media_player`, selected URI and progress helpers
are shared. Do not reuse them for guest selections: doing so would let one Echo
change another's controls or selection. Guest destination, selection, recents and
progress must be scoped independently to the device. Do not redesign owner-mode
shared selection as part of this work unless explicitly agreed.

Use shared dashboard includes/templates and a documented enrollment operation.
If HA/Kiosk cannot resolve the current device safely in a shared view, use generated
per-device entry points from the same source rather than a hand-maintained copy
of the entire dashboard. Client context may choose a view, but must not be trusted
by itself to authorise a privileged backend command.

Target third-device setup:

1. Install/pair Kiosk and apply the shared fleet profile.
2. Register the discovered device and its native receiver once.
3. Run enrollment to generate/bind the guest configuration and any required account.
4. Choose permissions in the owner settings and run the enrollment checks.

No per-device YAML editing, database edits, copied Spotify credentials or fixed IP
should be necessary. Any unavoidable native pairing step must be documented.

## Mode transitions and isolation

On entry, navigate the local device to its guest home and hide/protect owner
navigation, notifications and app routes. Do not resume or expose an existing
Spotify queue as guest music. Confirm with the owner whether entry should stop
an existing owner session on that Echo or wait until it finishes. Never stop or
transfer music on other speakers as a side effect of guest mode.

On exit, restore the owner navigation and intended owner authentication. Do not
automatically start music, change thermostat settings or undo an active boost.
Retain native local receiver availability and avoid duplicate Sendspin identities.
Define a recovery route for offline devices and restarts.

A kiosk mode switch is not, by itself, a Home Assistant authorisation boundary.
Inspect the kiosk login, access token, generic service-call access and protected
settings before selecting a security model. Either limit the guest identity and
approved backend routes appropriately or document the remaining trusted-guest
limitation and obtain acceptance. Do not claim isolation based on hidden tabs.

## Weather pane design

Use the current hourly weather provider and existing ApexCharts component where
possible. Fetch hourly forecast data through HA's supported forecast action and
cache it centrally; do not assume forecast arrays remain in weather attributes.

Proposed composition:

- Full-width, next-24-hours temperature curve with degree labels and gridlines.
- Subtle blue rain-probability bars on a separate 0–100 percent scale.
- A visible current-time line and combined tooltip with units.
- Conditions icons at matching forecast times, preferably within the graph.
- A compact current-conditions, daily high/low and sunrise/sunset summary.

Test whether icons can be overlaid cleanly with the existing components. Use an
aligned native hourly icon strip if the overlay requires fragile custom rendering.
Verify probability data exists; do not label precipitation amount as likelihood.
Use the same local timezone for all series and handle midnight and clock changes.
Show unavailable/stale forecast information explicitly rather than fabricated data.

Share this pane between guest and owner dashboards. Cache on sensible intervals
and weather updates, not a rapid per-device poll. Test its actual 960×480 Echo
layout and wider/narrower screens with screenshots.

## Implementation sequence

1. Inventory both Echo identities, native players, HA accounts, Kiosk protected
   navigation, fleet settings, Music Assistant restrictions and forecast fields.
   Save a configuration backup and record the existing functioning owner behaviour.
2. Resolve the music identity and device-context decisions with a small proof of
   concept. Demonstrate rejected Spotify and cross-Echo playback before building UI.
3. Create the SSD music repository and native local/radio sources; verify guest
   provider selection, fallback rejection and offline local playback.
4. Implement device policy and guarded guest actions, with independent music state.
5. Add the reusable guest dashboard and shared Weather pane. Preserve owner/CrowPanel
   entities, music sources and existing notification preferences.
6. Add mode transitions and per-device notification/voice safeguards; verify native
   player/browse authentication and protection of owner routes.
7. Pilot on one Echo, test with screenshots, then deploy to the second using enrollment.
   Validate that a third device requires only the documented short setup procedure.
8. Document operating controls, source maintenance and recovery; commit/push only
   when requested. Keep credentials, library files and private runtime state out of Git.

## Acceptance tests

- Two guests can independently choose different local music/radio on their own Echos.
- Guest playback cannot target Kitchen, Snug or another Echo, even through alternate
  native controls, a direct URI or a stale selector/queue.
- Guest playback neither uses Spotify nor interrupts an owner's Spotify session.
- Removing an allowed source does not broaden permissions or enable Spotify fallback.
- Recents contain the correct device's approved items, not owner Spotify history.
- Shuffle/volume work on supported content; feedback clears on success and timeout.
- Disabled heating/hot-water actions cannot be triggered through hidden cards,
  generic links or voice routes; allowed controls respect limits and show feedback.
- Guest Wi-Fi and intercom remain accessible; admin credentials/settings do not.
- Camera alerts are suppressed only for guest-mode devices and restored on exit.
- Reboots, DHCP changes and temporary outages preserve the intended guest policy.
- Owner dashboard, CrowPanel, heating integration and existing music still work.
- Weather units, axes and hourly conditions are accurate and readable without scrolling
  on the Echo; unavailable data and narrower desktop layouts remain understandable.
- A new Echo can be enrolled without manually duplicating dashboard YAML or a long
  sequence of account creation, token copying and speaker selection.

## Rollback and remaining decisions

Deploy additively and pilot one device. Keep the owner dashboard, existing sources
and original receiver identities intact. Rollback restores the previous kiosk
entry/authentication and notification routing, then disables the new guest routes.
Do not delete the music library or reset unrelated HA/MA state during rollback.

Before implementation, settle temperature limits, boost durations, intercom
destinations, initial music/radio content, local upload method and owner-exit
mechanism. The music identity strategy and native mode/authentication switching
remain verification gates, not settled assumptions.

## Reference documentation

- [Music Assistant user restrictions](https://www.music-assistant.io/settings/user-management/)
- [Music Assistant local files](https://www.music-assistant.io/music-providers/local-files/)
- Current implementation: `packages/echo_media_selector.yaml`,
  `packages/echo_recent_music.yaml`, `packages/echo_recent_music.py`,
  `packages/echo_camera_kiosk.yaml`, `config/echo-dashboard.yaml`.
- Existing guest network presentation: `GUEST_WIFI.md` and `dashboards/guest-wifi-view.yaml`.
- NAS music service: `../UbuntuNAS/MusicAssistant/README.md`.

## Implementation checkpoint — 4 October 2026

Guest mode is **not enabled**. The owner dashboard and existing music identities
remain in place; a restricted pilot music identity is prepared but not activated.

- Shared Weather view deployed to the Echo dashboard. A standard-library Python
  fetcher supplies Open-Meteo hourly temperature, actual rain probability and
  condition icons for Launton. The existing MET.no provider does not supply rain
  probability. Refresh is every 30 minutes; a cache is usable for at most three
  hours, with a visible cached/unavailable warning. Configuration validation and
  forecast unit tests pass. The layout has been checked on Master Bedroom - Echo Show.
- `packages/echo_guest_enrollment.py` is a native-API enrollment tool, not a
  deployed guest-mode controller. It rejects unapproved/empty sources and avoids
  duplicate accounts on repeat enrollment. Combined players require one explicitly
  enrolled Sendspin child, with matching canonical parent and no other outputs.
  Master Bedroom - Echo Show's relationship is verified; the pilot account is provisioned but
  has not been activated on Kiosk. Direct-player/local-provider visibility and
  denial of user management have been checked with its restricted token.
- The read-only `/srv/media/music` SSD library mount at `/media/music` is now
  deployed. Music Assistant was recreated while all players were idle; it is
  healthy and its native Local Files provider is available. The library is empty.
- Music Assistant supports native per-user player/provider filters and account
  creation APIs. Their complete enforcement (including merged library and queue
  routes) remains an acceptance-test gate, not a security claim.
- Kiosk Remote Admin requires authenticated access before verifying protected
  exit, fleet-local credentials and native mode transitions. Echo Show 2 was
  offline during preflight. The current HA kiosk account has broad access;
  dashboard visibility alone cannot enforce guest permissions.

Pending owner choices: allowed heating range/boost durations, initial local
music/free radio, intercom destinations and protected exit. Keep optional climate
permissions off until specified. Next implementation stage must resolve native
credential transitions and receiver mapping before piloting guest mode.

### Authenticated Kiosk inspection — 4 October 2026

- Master Bedroom - Echo Show remote administration is reachable with temporary
  owner-provided access. No guest-mode settings have been enabled.
- Native settings support `kiosk.enabled`, a protected exit gesture and
  `kiosk.pin`, allowed quick actions, `ha.token` and `sendspin.ma_token`.
  Kiosk mode is currently off and the exit PIN is unset. Voice is enabled.
- The active Echo Shows fleet profile shares both HA and MA tokens, dashboard
  content, Kiosk settings and Voice Satellite settings. A per-device transition
  must not push guest tokens, navigation or voice policy to other Echos. Resolve
  the profile exclusions before testing an account switch on the leader.
- The guest MA account's `players/all` exposes only its enrolled Echo; Spotify
  is absent from its returned providers and user administration is denied.
  However `player_queues/all` returns queues for other speakers. This is a read
  visibility gap, not evidence that control is allowed. Installed queue code
  has a player-permission guard; command coverage and URI fallback still need
  testing before claiming complete isolation.
- Native Kiosk protection does not turn the existing broad HA kiosk identity
  into a restricted identity. Owner acceptance of a trusted-guest UI boundary,
  or an actually restricted guest action surface, remains required. Do not
  silently equate hidden navigation with backend permissions.

### Trusted-guest pilot preparation

The owner accepted the trusted-guest UI boundary on 4 October. Keep the existing
HA login; restrict MA through each Echo's own guest identity. This is protection
against accidental access, not a claim of hostile-user HA authorization isolation.

- Fleet profiles Default and Echo Shows now exclude per-device Kiosk protection,
  guest navigation, native media-player selection, voice enablement and MA token
  settings. MA tokens are no longer shared as credentials, and dashboard cloning
  is off. Existing follower configuration is not deliberately replaced/reset.
  Other shared settings, including the existing HA credential, remain shared.
- Prepared `dashboards/echo-guest-show-1.yaml`, with Home, Weather, Music,
  Intercom and Guest Wi-Fi. It reuses the shared weather/Wi-Fi views and fixes
  playback controls to `media_player.echo_show_1`. Native MA browsing must only
  be opened after switching to the restricted account. Do not expose this view
  as an active guest experience before that transition is verified.
- Prepared `packages/echo_guest_mode.yaml` with restored per-device guest policy
  helpers and YAML dashboard registration. Heating/hot-water controls are absent
  from the pilot; their helpers alone do not implement permission enforcement.
- Camera delivery has a per-device guest-mode guard for Echo 1; Echo 2 delivery
  remains unchanged. The revised package has not yet been loaded into HA.
- YAML include resolution and HA configuration validation pass. Guest mode is
  still off. Pending: owner-set PIN, HA configuration load, safe persistent mode
  transition/rollback, MA browser authentication verification and screen review.
  Temporary Kiosk admin access expires after one day and is not a permanent
  credential for a mode controller.

### Pilot transition tested — 4 October 2026

- HA has been restarted with the validated guest package and dashboard. Owner
  controls are in Panel Configuration → Guest panels. The underlying guest-state
  helper is not the user-facing switch: the script drives it after native steps.
- `echo_guest_controller.py` resolves the Remote admin sensor and verifies the
  stable Kiosk ID, refuses transitions during playback, checks fleet exclusions
  and a configured PIN, saves a narrow private owner snapshot, shields the screen,
  replaces the MA-origin login explicitly and restarts the app to close old owner
  connections. Settings/credentials/Sendspin ID are preserved for owner recovery.
- It suppresses camera alerts during transitions and guest mode, disables voice
  in guest mode, and leaves other speakers alone. A stopped queue on this Echo
  is cleared on guest entry to prevent resuming an owner's old Spotify queue;
  listening history and library items are not removed. A failed rollback keeps
  camera alerts suppressed and reports recovery needed rather than success.
- The guest-to-owner round trip succeeded; the actual guest music browser shows
  the enrolled Echo and its own PWA client rather than Kitchen/Snug. Full provider
  URI/fallback enforcement is still not claimed. Queue read visibility remains
  the previously documented native limitation.
- The actual Home screenshot was checked at 960×480. Reduced clock/forecast
  height avoids scrolling. Generic HA media Browse is not exposed: fixed playback
  tiles open native Kiosk Now Playing, and browsing uses the restricted MA token.
- Six controller unit checks and full HA config validation pass. API differences
  found during pilot testing are handled: plain settings export omits secrets;
  evalJs returns string booleans; app restart closes its HTTP response connection.
- Echo restored to owner mode after testing. Controller still has only temporary
  one-day access. Owner must use `echo_kiosk_access.py` to issue persistent access
  before normal use. Heating/hot-water policy and second-Echo enrollment remain
  later work; guest UI currently offers neither heating nor hot water controls.

### Persistent-access pilot ready

- Owner issued long-lived native Kiosk access using `echo_kiosk_access.py`.
  Installed in `/config/echo-guest/kiosk-admin.json` (0600, parent directory
  0700); private owner snapshot is also 0600. Neither is source controlled.
- Tested the actual HA script actions, not just the standalone controller:
  Guest mode → Restore owner mode → Guest mode all completed successfully.
  Owner mode restored the original music credential, voice and native settings.
  Kitchen and Snug playback state/content were unchanged in both directions.
  Guest entry cleared the Echo's idle queue and installed its restricted token.
- Native restart temporarily marks the HA Remote admin sensor unavailable.
  Controller now caches the last successful address privately and accepts it
  only after the same stable Kiosk identity check. Fresh HA-discovered addresses
  take precedence, so DHCP changes are not pinned to that cache.
- Pilot left in guest mode for owner review. Use Panel Configuration → Guest
  panels → Restore owner mode to return; stop this Echo's music first. Native
  settings remain protected by the owner-set PIN. Second Echo has not switched.
- Six unit checks and full HA configuration validation pass. Heating/hot water
  remain absent, local library remains empty, and actual guest radio playback,
  all pane layouts and multi-device enrollment still need owner acceptance.

### Guest media and weather refinement

- Guest Media now uses the owner-style native artwork card and matching right
  rail, with guest recents and approved local music/radio selectors. There is no
  Spotify, speaker selection, endless mix or Music Assistant browser button.
- A native universal player supplies the same card/volume controls, using a
  metadata-only sensor rather than inheriting unrestricted browse/source flags.
  All commands use the enrolled guest token and fixed Echo output; selections
  must be in the cached approved catalog and resolve to an allowed provider URI.
- Guest Home uses the same native artwork card in a shorter full-width tile.
  Reviewed actual 960×480 screenshots: Home, Media and Weather fit without scroll.
- Shared Weather keeps translucent blue rain-probability columns and adds a
  subdued warm full-height daylight band from Open-Meteo's hourly day/night flag. This
  extra flag is stripped from the standard HA weather entity's forecast schema.
- Three provider-filter checks and two weather checks pass, full HA config is
  valid, and a same-volume command through the guest player returned Ready.
  Current catalog contains 40 radio stations; the NAS local library is empty.
- Pilot remains in guest mode. From an owner HA session, use Panel Configuration
  → Guest panels → Restore owner mode, after stopping this Echo's playback.
  The native Kiosk PIN unlocks settings; it does not itself switch guest/owner.

### Clock screensaver music indicator

- `packages/echo_screensaver_music.yaml` exposes
  `sensor.echo_show_1_screensaver_music`: selected dashboard speaker in owner
  mode, fixed Master Bedroom Echo in guest mode. Track and artist are joined on
  one line; paused/idle/unavailable players produce an empty value.
- Native Entity widget configuration is stored in
  `frontend/echo-show-1-music-widget.json`. Installed at bottom-left with no name
  line, subdued text and a small music icon. Blank values hide the native widget.
  No full-screen media view, player controls, artwork or clock changes.
- Existing weather widget retained. `screensaver.widgets` is excluded from both
  fleet profiles because entity bindings are per-device; provision an equivalent
  sensor/widget for subsequent guest Echo enrollments rather than sharing this
  Echo's guest-aware sensor. Other screensaver settings remain fleet-managed.
- Widgets are not owned by guest/owner transitions and therefore persist across
  mode changes. Full HA config validated; actual clock screenshot checked using
  a temporary preview value, then the real blank sensor value was restored.

### Owner/guest dropdown and automatic stop

- Panel Configuration → Guest panels now has an Owner/Guest selector for
  Master Bedroom - Echo Show, plus transition status. Button confirmations and
  the initial-pilot wording have been removed. Echo Show 2 is explicitly marked
  not configured rather than exposing a mode control without enrollment.
- The selector runs the same guarded native transition asynchronously; its
  displayed mode changes only after successful account/dashboard installation.
  Selecting the current mode is a no-op when its settings already match.
- Active or paused playback on the enrolled Echo is stopped automatically and
  polled for idle/off/standby (up to 15 seconds) before credentials change.
  Unavailable playback or failure to stop aborts without changing credentials.
  Exception: when the identity-verified native `sendspinStatus` explicitly
  reports a followed `remotePlayer` and both local `running` and `connected`
  are false, the local receiver is intentionally inactive, so switching is
  safe. Do not stop the followed speaker: its `playing` state describes another
  room, not local audio. Missing/ambiguous native status still fails closed.
  This fixes the Kitchen Show's blocked transition while following Kitchen
  Sonos (29 October 2026); no reconnect service or background polling is needed.
- Eleven controller tests pass, including idle, active, paused, unavailable and
  stop-timeout cases. Full HA config is valid. Tested Guest → Owner via the real
  dropdown: Owner mode succeeded; Kitchen and Snug were unchanged. Device left
  in owner mode after this check; active-stop behavior is covered by unit tests.

- Mode status is now conveyed by the selector's left-hand icon, not a separate
  editable input_text row. Owner/Guest use account icons; switching uses an
  amber spinner and temporarily disables the dropdown; errors use a red warning.
  A native hover tooltip/accessible label contains the actual transition detail.
  The optional status handling in `echo-select-row.js` does not change the music
  dropdowns. Five icon-template tests and full configuration validation pass.

### Study Echo enrollment — 4 October 2026

- Echo Show 2 is now **Study - Echo Show** in Kiosk Satellite, Home Assistant
  device displays and Music Assistant (combined player and Sendspin receiver).
  Stable entity/device IDs are retained to preserve existing automations.
- Panel Configuration → Guest panels now exposes both Owner/Guest dropdowns;
  `select.study_echo_mode` controls the Study device. This supersedes the earlier
  notes describing Echo Show 2 as not configured.
- Study uses the shared owner dashboard and its own matching guest dashboard,
  guest-aware clock music sensor and native screensaver widget. The weather
  widget is retained. Owner music selection now includes Study - Echo Show.
- Its separately enrolled guest account is restricted to the Study output and
  approved local/radio providers. The current catalog has 40 radio stations;
  the NAS local library remains empty. Guest camera notifications are suppressed.
- The existing owner settings PIN is also installed on Study. Fleet profiles
  exclude device-specific credentials, mode/navigation settings and screensaver
  widgets, preventing a fleet sync from overwriting guest isolation.
- Actual 960×480 guest Home and Media screenshots fit the screen. Tested radio
  playback with BBC Radio 4 at low volume, then switched to Owner while playing:
  playback stopped automatically, owner credentials and voice settings returned,
  and Master Bedroom, Kitchen and Snug remained unchanged. Study is left in Owner.
- Seventeen guest/controller unit tests pass. Full Home Assistant configuration
  validation reports no errors or warnings. Private enrollment credentials and
  owner recovery settings remain outside source control.

### Six-device fleet expansion — 25 October 2026

Four additional Shows are enrolled, retaining the original two identities:

| Stable key | Name | HA area | Initial address |
| --- | --- | --- | --- |
| echo_show_3 | Kitchen - Echo Show | Kitchen | 192.168.0.79 |
| echo_show_4 | Ground Floor Hall - Echo Show | Hall | 192.168.0.80 |
| echo_show_5 | Guest Double Bedroom - Echo Show | Guest Double Bedroom | 192.168.0.81 |
| echo_show_6 | Second Floor Green Bedroom - Echo Show | Green Bedroom | 192.168.0.82 |

- All six run Kiosk Satellite 2026.10.40 and use the existing **Echo Shows**
  fleet profile. Local settings, identity, music credentials, camera config,
  widgets and independently controlled screensaver enablement stay excluded
  as before. No additional always-on service was introduced.
- Shared owner navigation/presentation is seeded from the leader. New Android
  installations also need system dark mode (`adb shell cmd uimode night yes`),
  normal microphone/camera/overlay grants, battery exemption, Kiosk as Home,
  disabled swipe keyguard, and the originals' plugged-in keep-awake setting
  (`adb shell settings put global stay_on_while_plugged_in 3`). This prevents
  Android's system idle clock taking over; Kiosk's own screensaver and manual
  sleep remain available. Companion APKs can be copied from an existing
  Show without transferring personal application data; Spotify app login is
  intentionally not cloned.
- `packages/echo_fleet_provision.py` documents the owner-run native API phases:
  `configure` pairs the named units, `integrate` binds encrypted ESPHome,
  HA areas and stable MA players, and `finalize` creates restricted music
  accounts and local widgets. Its bootstrap address/name inventory is `ROOMS`;
  private initial-access inputs live in `/config/echo-guest/new-access.json`.
  Ongoing automations use the enrollment registry and HA-discovered admin
  sensors, not fixed bootstrap addresses. Controller sessions are issued for
  365 days, matching the existing Shows, rather than leaving temporary setup
  sessions in production.
- New per-device packages/dashboards were generated from the working Study
  layout with verified HA device IDs. Owner speaker selectors and music bridges
  now support all six; guest CLI/UI scopes are no longer hardcoded to two.
  Guest mode still uses the trusted-guest UI boundary described above, not
  hostile-user Home Assistant authorization isolation.
- All four start in **Owner** mode. Panel Configuration → Guest panels exposes
  all six mode dropdowns. Guest entry stops local playback, disables native
  **voice**, suppresses camera alerts/views, and limits music to its own
  receiver and approved local/radio sources. Guest exit restores owner settings.
- Screen-backlight entities are excluded from Assist and room lighting cards.
  All native voice satellites are registered against their actual HA rooms.
  Each Show has six verified dual-camera views and its own snapshot source.
- Verification: the complete 88-test Echo suite and HA config check pass.
  Guest Double Bedroom completed a guest/owner round trip with native voice
  confirmed off while guest. All four new Shows passed a simultaneous saved
  Snug person-detection trial: notifications delivered, populated dual views,
  and automatic return after 15 seconds with leases cleared.

### Lighting pane — 4 October 2026

- Added Lighting second, immediately after Home, for owners and both guest
  dashboards. Owner controls use a browser-local room dropdown; guests are fixed
  to the enrolled Echo's current Home Assistant device area, with no fallback.
- Native light tiles provide on/off, brightness and colour temperature where
  supported; their more-info dialog retains colour and effects. Existing Hue
  scenes appear as short named buttons with appropriate icons. Room-wide on/off
  does not double-command bulbs through both their group and individual entity.
- Screen backlights are excluded. Study currently has one ceiling light and
  five Hue scenes; Master Bedroom currently has no connected lighting entities,
  so displays an explicit empty state. Assigning new lights to the room and
  reloading will populate the panel without editing the dashboard.
- Per-Echo owner default uses the native Kiosk device-information bridge, matched
  to the consistently named ESPHome device in HA. No per-device injected script
  or shared room helper is required. An experimental injected localStorage
  binding was removed after fleet-sync testing exposed an overwrite. Guest views
  use their own explicit stable device IDs. This remains trusted-guest UI locking,
  not an additional HA authorization boundary.
- Actual Study owner/guest layouts reviewed at 960×480; room selection checked
  without sending light commands. Dashboard config validation passes. See
  `frontend/README.md` for provisioning and recovery details.

- Colour-mode refinement: the white-temperature slider is hidden while a light
  reports HS/XY/RGB colour mode. A compact “Switch to white light” action explicitly
  selects warm white at 3000 K, clamped to that light's supported range, without
  changing its brightness. White mode restores the native temperature slider;
  only the affected tile is updated, retaining room selection and scene controls.
  Verified both directions using simulated frontend states and a captured,
  unsent service call on Study; no physical lighting state was changed in testing.

- Lighting layout refinement: individual lights now fill a roughly 75%-width
  grid on the left, with a sticky 25%-width scene rail on the right. The duplicate
  room group tile is removed; room-wide on/off remains in the header. Compact
  icon-and-label scene shortcuts keep all five Study favourites visible, while
  Hall shows its two bulbs side by side with Bright/Dimmed immediately accessible.
  On narrow phones, scenes move above the light controls. Actual Echo screenshots
  reviewed; scene command routing verified with a captured, unsent action.

- Updated split at the owner's request: lights use two columns in the left
  two-thirds; scenes use two columns in the right third. Scene icons sit above
  their labels to keep longer names legible in the narrower buttons. This
  supersedes the earlier 75%/25% single-column scene rail.

### Independent screensaver enable — 5 October 2026

- `screensaver.enabled` is excluded from both Default and Echo Shows fleet
  profiles on the leader and follower. Each device's native Screensaver enable
  switch is therefore independent; changing it does not enable/disable the other
  Echo. Owner/guest transitions do not own this setting, so the choice persists.
- All other fleet settings and existing per-device exclusions are retained.
  Both screensavers were left enabled. Verified native profiles on both devices
  and confirmed every screensaver setting was unchanged during provisioning.
- Future Echos should inherit these leader profiles. Do not remove the
  `screensaver.enabled` exclusion when refining fleet settings.
