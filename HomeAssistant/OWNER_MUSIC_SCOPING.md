# Independent owner music selection

All Shows still use `/echo-show`. The registered dashboard now loads
`dashboards/echo-scoped-dashboard.yaml`, a supported HA dashboard strategy.
`echo-owner-template` is a hidden YAML dashboard pointing to the existing
`echo-dashboard.yaml`. **Continue editing that canonical layout and its includes**;
there are no per-device copies of the layout to maintain.

`frontend/echo-owner-strategy.js` resolves the native Kiosk device name against the
enrolled `media_player.echo_show_N` friendly name. It substitutes only music helper
and script references, and adds `owner_device` to owner queue/search cards. Names
must match (as required already for the room lighting card). An unrecognized Kiosk
fails closed rather than accidentally controlling the shared selector. Desktop
browsers retain the original global selector. This is presentation/context routing,
not an authorization boundary; guest mode retains its separate restricted dashboard
and Music Assistant account.

Per Show, `echo_show_N_owner_*` helpers remember the selected speaker and recent
item independently. There is no `initial` on the speaker helper, so Home Assistant
restores the previous choice after restart. The initial default is Kitchen. Changing
a selector does not transfer or stop music. Two Shows deliberately selecting the
same speaker still control the same real playback queue.

`echo_owner_music_generated.yaml` is derived from `echo_media_selector.yaml` and
`echo_recent_music.yaml`. After changing their shared music logic, regenerate with
`python3 HomeAssistant/packages/build_echo_owner_music.py` and replace the generated
file with its output. The generated-file regression test detects stale copies.
The command-line catalogue sensor and preparation shell command stay shared: no
additional Music Assistant polling is introduced. Screensaver sensors use their
own owner selector while preserving the guest-mode local-player branch.

For a new Show, enroll its native/MA identities as usual, regenerate with `--count N`,
and give its screensaver sensor the same per-Show selector. No fleet setting, IP,
special owner URL, or extra owner Music Assistant account is needed. Existing guest
transitions and fleet synchronization remain unchanged.

Deployment: register `/local/echo-owner-strategy.js?v=1` as a module and update
`echo-jukebox-card.js` to the scoped version. Copy the source frontend files into
`config/www`; reload Home Assistant for dashboard registration, then refresh Shows.

Rollback: point the `echo-show` dashboard back to `echo-dashboard.yaml`, restart HA,
and refresh the Shows. Original global music helpers/scripts are retained. Restore
screensaver selectors to `input_select.echo_media_player` if fully reverting.

Verification: Python `test_echo_owner_music.py`, `test_echo_autoplay.py`,
`test_echo_jukebox.py`, `test_echo_music_progress.py`, `test_echo_guest_controller.py`;
JavaScript `test_echo_owner_scope.cjs` and `test_echo_queue_refresh.cjs`.
