# Remote development

`ubuntu-desktop` normally suspends after 15 idle minutes. Keyboard activity in
an SSH or VS Code Remote SSH session does not reset GNOME's graphical idle
timer, so an active development session needs an explicit sleep inhibitor.

Install the host-side monitor on `ubuntu-desktop`:

```console
sudo ./setup-ssh-sleep-inhibitor
```

The service checks for established connections whose local TCP port is 22. It
holds a systemd sleep inhibitor while at least one connection exists and
releases it within five seconds of the final disconnect. Brief administrative
SSH commands may therefore inhibit sleep briefly, while persistent VS Code
Remote SSH sessions keep the host awake for their complete lifetime.

The monitor does not change the existing 15-minute idle-suspend policy. It is
also independent of the Sunshine stream inhibitor and the console wake setup.

The installer also enables `idle-suspend-watchdog.service`. GNOME can miss
retrying automatic suspend when its first attempt is blocked by an SSH or
streaming inhibitor. Every 30 seconds, the watchdog checks Mutter's actual
desktop idle time, GNOME's configured AC suspend policy, GNOME suspend/idle
inhibitors, logind sleep blockers, and established SSH connections. Once all
checks allow sleep for 60 seconds, it requests logind's `SuspendWithFlags(1)`
directly. Flag 1 (`SD_LOGIND_ROOT_CHECK_INHIBITORS`) ensures both block and
block-weak inhibitors apply even though the watchdog runs as root. This avoids
`systemctl`'s separate logged-in-user veto: disconnected SSH sessions must not
prevent sleep merely because logind still lists them. Live SSH connections
remain independently checked and inhibited. It does not depend on logind's stale `IdleHint`, change the
15-minute idle threshold, or bypass application inhibitors. Missing/failed
checks prevent suspension. On battery, GNOME remains solely responsible.

Verify without putting the PC to sleep:

```console
sudo /usr/local/sbin/idle-suspend-watchdog --check
systemctl status idle-suspend-watchdog.service
journalctl -u idle-suspend-watchdog.service
```

## Home Assistant sleep control

Home Assistant uses a separate SSH key that is constrained by
`authorized_keys` to `/usr/local/sbin/homeassistant-suspend-ssh`. It cannot
open a shell or forward connections. The forced command accepts only `probe`
and `suspend`; suspension is queued through a root-owned helper so Home
Assistant receives a successful response before the network drops. An
explicit sleep request bypasses active inhibitors, including the short-lived
inhibitor created by Home Assistant's own SSH connection; both dashboards
therefore require confirmation before sending it.

Generate and retain the private key only in Home Assistant's ignored runtime
configuration, then install its public half on `ubuntu-desktop`:

```console
sudo ./setup-homeassistant-suspend abhi /path/to/ubuntu-desktop-suspend.pub
```

The installer adds a narrowly scoped sudo rule for the root-owned suspend
helper. It does not grant Home Assistant general SSH or sudo access.

The corresponding Wake-on-LAN relay is documented under
`UbuntuNAS/RemoteDevelopment`.
