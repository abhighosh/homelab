# Echo Show app update helpers

The LineageOS Show 5s run Kiosk Satellite as an ordinary app. Android 11
normally requires confirmation on the device for each app update.

Kiosk Satellite includes an optional update helper that allows updates started
from Home Assistant, fleet management or remote administration without that tap.
It does not enable scheduled updates or install an update by itself.

## Current deployment

Verified ready on 2 December 2026:

- Master Bedroom - Echo Show
- Study - Echo Show
- Ground Floor Hall - Echo Show

Other Show 5s were offline and are not yet configured. Kitchen - Echo Show 8
runs the Kiosk Satellite OS image and was left unchanged.

## Starting after a reboot

Use the device's current network address, with Android debugging enabled and
the Pi authorized. Start the bundled helper using the official command:

```sh
adb connect DEVICE_IP:5555
adb -s DEVICE_IP:5555 shell "content read --uri content://me.jxl.kiosk_satellite.update-helper/start | sh"
```

Expect `ready` and confirmation that the helper started. Running the command
again is safe when it is already ready. The computer can then disconnect.

The helper survives Kiosk Satellite restarts and app updates, but stops on a
device reboot or when debugging is disabled. There is currently no automatic
restart job on the Pi. Keep debugging access restricted to the trusted network.

The helper only accepts Kiosk Satellite packages; Android still validates their
signatures. It does not require root, device ownership or an accessibility
service. Unlike device ownership, it does not commit the panel to a setup that
requires a factory reset to undo.

Reference: [official update documentation](https://github.com/jxlarrea/kiosk-satellite/blob/main/docs/updates.md#optional-update-helper).
