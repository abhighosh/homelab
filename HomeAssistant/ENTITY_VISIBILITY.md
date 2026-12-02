# Entity visibility tidy-up — 1 November 2026

Changes made through Home Assistant's entity registry WebSocket API, not by
editing live storage. Entities remain enabled; IDs and integration configuration
are unchanged. No playback, lighting, or scene action was issued.

## Hidden from automatically generated interfaces

- `media_player.hall_sonos`
- `media_player.kitchen_kitchen`
- `light.floor_0_hallway_floor_0_hallway`
- `light.floor_1_study_floor_1_study`
- `light.floor_1_guest_double_bedroom_floor_1_guest_double_bedroom`
- `light.hallway_side_table`
- `light.1f_hallway_1f_hallway`
- `light.hall_hatch`
- `light.snug_snug`
- `light.kitchen_kitchen`

The Sonos entities are still required by CrowPanel controls, artwork and
favourites automations. The corresponding Music Assistant Kitchen and Hall
entities remain visible. The hidden Hue room/zone entities all have individual
Hue lights assigned to the same HA area; physical bulbs/plugs remain visible.
Hue scenes and room/zone definitions were not removed.

## Retained after review

- `light.green_bedroom_green_bedroom` and
  `light.master_bedroom_master_bedroom`: no individual Hue lights are currently
  assigned to their HA areas. Keep these controls until physical light area
  assignments have been checked; this does not prove the Hue groups are empty.
- TV control, Chromecast, DLNA, Apple TV and MA endpoints represent different
  protocols/functions, not interchangeable duplicates. Existing descriptive TV
  names are retained.
- Echo guest universal players are intentional restricted control wrappers.
- Echo screen backlights are device controls, not room bulbs; the Echo lighting
  card already excludes them from room lighting.

## Verification and reversal

Read back all ten registry entries: hidden, not disabled. Lighting control unit
tests passed. Explicit dashboard/automation references continue to resolve;
hiding is not deletion and is not an access-control boundary. No physical light
or playback action was run as part of verification.

Pre-change visibility values are stored privately on the Pi at
`HomeAssistant/config/entity-visibility-backups/20261101T174502Z.json`.
To undo, open Settings → Devices & services → Entities, find the entity, and
enable **Visible**. Keep **Enabled** on throughout.

Reference: https://www.home-assistant.io/docs/configuration/customizing-entities/
