# Pi network startup recovery — 9 November 2026

## Incident and scope

After the power cut, Nginx Proxy Manager and AdGuard failed to bind
`100.99.54.40` because Docker restored them before Tailscale had assigned its
address. Docker recorded `cannot assign requested address`; `unless-stopped`
did not recover those initial startup failures. Most other Pi containers were
healthy. Starting the proxy restored HTTP access. AdGuard additionally had no
network attachment after `docker start`: recreating only that service from
Compose restored DNS, preserving its bind-mounted configuration and data.
Hive's startup timeout had become a setup/authentication error; a supported
integration reload restored heating and hot-water entities without changing
setpoints or credentials. NAS containers and native Syncthing were healthy.

## Installed design

1. A Docker systemd drop-in orders Docker after the Tailscale daemon and runs
   `tailscale wait --timeout=30s`. This checks the local interface/IP, not
   public DNS or internet access. The command is deliberately allowed to fail:
   Docker and local services proceed after at most 30 seconds even if Tailscale
   is unavailable. It does not add a dependency on the Pi's own DNS resolver.
2. A separate boot-only timer first runs at 45 seconds, then retries every
   30 seconds. It waits for the exact configured LAN/Tailscale addresses and
   checks only AdGuard and NPM. Healthy containers are not restarted. Stopped
   containers are started; a missing `proxy` network attachment is repaired by
   recreating only that Compose service, with existing images, no pull/build,
   no dependency restart and no volume deletion. Unexpected Compose ownership
   fails closed. Missing containers require manual review; this helper does not
   install new stacks.
3. Completion requires both configured container health checks, a LAN DNS
   response, Homepage HTTPS through NPM with certificate validation, and
   successful internal-name resolution inside Home Assistant and Homepage. If this
   boot's HA logs contain a Hive API timeout, it checks the supported HA API
   and allows one reload of an existing Hive `setup_error` entry with reason
   `could not authenticate`. Other Hive states and genuine credential errors
   without that startup timeout are untouched. No heating commands are issued.
4. A `/run/pi-network-boot-recovery/complete` marker prevents further recovery
   actions for the rest of that boot. This is **not** an ongoing watchdog that
   restarts services intentionally stopped later. `/run` is cleared on reboot.
   The timer's subsequent condition checks do not run the Python helper.
5. Recovery shares the backup lock and defers during backup/recovery work.
   There is no Docker/Tailscale daemon restart, changed firewall exposure,
   public listener, credential rotation, image update or NAS change.

The LAN and Tailscale addresses must still be available for AdGuard to bind
all its configured listeners. Other local containers can operate without them;
this change does not provide LAN DNS during a prolonged Tailscale failure.

## Apply

```sh
sudo bash /home/abhi/Docker/Maintenance/install-pi-network-boot-recovery
```

This installs the reviewed helper and systemd files, reloads unit definitions,
enables the timer, and runs one recovery check now. It **does not restart Docker
or reboot the Pi**. The Docker readiness pre-check takes effect on its next
start. The installer refuses to overwrite a differing drop-in at its own path.

```sh
systemctl status pi-network-boot-recovery.timer
journalctl -u pi-network-boot-recovery.service -b --no-pager
python3 /home/abhi/Docker/Maintenance/pi-network-boot-recovery.py
```

The last command is read-only; it prints only readiness/network booleans.
Full container command-line or configuration dumps must not be published.

## Verification status

### 11 November follow-up: stale application DNS

The DNS/proxy services were healthy, but Home Assistant and Homepage had
retained `1.1.1.1` / `1.0.0.1` as upstream DNS from their earlier creation/start.
These public resolvers return NXDOMAIN for the private Frigate/OpenWebUI names.
Restoring AdGuard alone therefore did not restore these consumers. This was
not evidence of a new NAS outage or broken snapshot generation.

Home Assistant and Homepage now explicitly use `192.168.0.220` in Compose.
Both were recreated individually with existing images, without restarting
Docker, AdGuard, NPM or the NAS. Homepage keeps Docker's embedded resolver for
Compose service names, with AdGuard as its external resolver. Public DNS is
intentionally not a fallback for private names.

Verified live: Frigate stats and events widget responses both HTTP 200;
Frigate, OpenWebUI and HA HTTPS reachable from Homepage; HA snapshot proxy
returns a valid JPEG; HA weather and hourly forecast restored. The NAS camera
stack remains guarded by its recording-disk mount check and retrying systemd
supervisor. Other NAS containers retain `unless-stopped` restart policies;
host-network Music Assistant and Scrypted use the host's systemd resolver.

The boot helper now also probes DNS from inside HA and Homepage before marking
recovery complete. A failure only defers completion and logs the consumer; it
does not blindly restart applications. Fifteen unit tests pass, including
consumer timeout/failure cases. The updated helper was installed using the sudo
installer and its installed copy matches the source; live read-only checks pass.
No power-cycle test was performed. The existing limitation during a prolonged
Tailscale interface failure remains: DNS/proxy bind to that IP as well as LAN.

Twelve isolated tests cover no action on healthy/slow-starting containers,
delayed addresses, failed binding followed by a missing endpoint, scoped
recreation without image pulls, wrong ownership, backup locks, completion and
pause markers, and readiness failure. Shell syntax and source checks pass.
Live read-only readiness and native Tailscale checks are run before handoff.
Installation verified at 21:30 GMT on 9 November: installed helper, service,
timer and Docker drop-in match the reviewed source. The timer is enabled;
the initial run completed successfully at 21:29:16, confirmed DNS/proxy health,
and found Hive already loaded (no integration reload needed). Subsequent timer
activations correctly skip the helper because this boot is marked complete.
Docker was not restarted. An actual reboot/readiness-order test remains pending;
mocked tests and a successful online check are not a real power-loss test.

## Pause / rollback

To prevent the remaining boot recovery attempts during manual maintenance:

```sh
sudo systemctl stop pi-network-boot-recovery.timer pi-network-boot-recovery.service
```

For a deliberate retry in the same boot, first stop the timer/service, then
remove only `/run/pi-network-boot-recovery/complete`, and start the timer/service.
Do not do this during a backup. The Hive attempt marker is deliberately separate
to prevent repeated authentication reloads during that boot.

Rollback: disable the recovery timer, remove only the installed
`docker.service.d/pi-network-boot.conf` drop-in, and run `systemctl daemon-reload`.
No daemon restart is needed to remove the ordering for its next start.
Container restart policies, listener bindings and persistent data are unchanged.

References:
- https://docs.docker.com/engine/containers/start-containers-automatically/
- https://tailscale.com/docs/reference/tailscale-cli
