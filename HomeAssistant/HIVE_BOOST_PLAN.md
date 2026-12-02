# Echo climate boost controls

## Existing native controls (verified 27 October 2026)

- The common duration helper applies to heating and hot water.
- The duration tile uses HA's native inline `select-options` dropdown rather
  than opening entity more-info/history. No recorder/history settings change.
- Existing conditional tiles already change from Boost to Stop boost when the
  native Hive boost binary sensor becomes on.
- Heating cancellation calls `hive.boost_heating_off`; hot-water cancellation
  calls `hive.boost_hot_water` with `on_off: off` through the existing scripts.
  Keep the confirmation dialogs and native Hive status checks.
- The installed HA Hive entities expose active status, but no remaining-time
  or expiry attribute. The upstream Python client has getBoostTime methods,
  but they are not exported as HA entities/attributes. Do not patch the
  integration or introduce a second Hive login just for a countdown.

## Proposed timer enhancement (not implemented)

1. Keep the current compact four-control row. An active boost tile should
   clearly say **Cancel heating boost** / **Cancel hot water boost**, with
   approximate remaining time as secondary information where available.
2. Use two independent, restore-enabled HA timer helpers as UI mirrors only.
   Capture duration when each start action is requested; initialize its timer
   only after a successful service call and native active-status confirmation.
   Account for the wait using the captured request timestamp rather than
   starting a fresh full duration when the next cloud poll arrives.
3. Hive remains authoritative. Timer completion must NEVER send an off action,
   start another boost, change a thermostat mode or restore a guessed schedule.
   Native cancellation handles returning to the appropriate previous mode.
4. When Hive reports boost off, clear the matching UI timer. When a native
   cancel action succeeds, show cancelling until Hive confirms off; do not
   falsely present a failed cloud request as successful. Changing the shared
   duration selector during an active boost must not change its countdown.
5. If Hive is unavailable, show status unavailable and avoid a reassuring
   inferred off state. If a timer finishes while Hive still reports boost on,
   show active / awaiting update rather than zero implying boost has ended.
6. Boosts started or modified in Hive's own app may have an unknown expiry.
   Display **Boost active** without a fabricated countdown. A remote extension
   that leaves the binary sensor on cannot be reliably detected with the
   current integration, so label dashboard countdowns as estimates and never
   treat them as authoritative. Reconcile restored timers against native
   status after HA startup; do not infer expiry from the current selector.
7. Test UI states with isolated fake entities first. Any real heating/hot-water
   start/cancel test requires explicit user agreement. Confirm the cloud polling
   delay is handled, both boosts can run independently, failures stay visible,
   and HA restarts or timer expiry never change real heating operation.

Native action references:
- https://www.home-assistant.io/actions/hive.boost_heating_off/
- https://www.home-assistant.io/actions/hive.boost_hot_water/
