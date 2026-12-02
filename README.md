# Homelab infrastructure

Compose definitions, non-secret service configuration, and reproducible host
tooling for the Pi, `ubuntu-nas`, and the on-demand `ubuntu-desktop`.

The Pi owns core networking and home control. The NAS owns always-on camera,
media and emulator-library workloads. The desktop is a gaming/development client
and may sleep without disrupting household services.

## Services

- AdGuard Home
- Homepage
- Glances on the Pi and NAS
- Frigate, Nest stream repair and Scrypted on the NAS
- Home Assistant
- ESPresense BLE room-presence pilot and optional Companion configuration
- Komodo with MongoDB and Periphery
- Mosquitto MQTT broker
- Nginx Proxy Manager
- ntfy
- Omada Controller
- OpenWebUI on the Pi (without a local Ollama backend)
- RomM and the authoritative Syncthing repository on the NAS SSD
- Music Assistant and e1001 artwork on the NAS
- Local voice recognition/synthesis on the Pi
- Uptime Kuma

Each service is kept in its own directory. Run Compose commands from that directory so relative bind mounts resolve correctly.

## Host tooling

- `UbuntuDesktop/Gaming` contains the declarative Steam autostart setup for the
  restricted TV gaming account.
- `UbuntuNAS/Frigate` contains the current NVR definition and disk-guarded
  systemd supervisor. Its database, model cache, credentials and recordings
  remain outside the repository on stable host paths. `UbuntuDesktop/Frigate`
  is historical, not the production deployment target.
- `EmuDeckSync` documents and rebuilds the LAN-only Syncthing integration
  between the Steam Deck and Ubuntu EmuDeck installations. Its scripts are
  recovery and maintenance tools; the live synchronization does not depend on
  the repository checkout.

Services with configurable local time use the `Europe/London` IANA time zone so
scheduled tasks and timestamps consistently follow the host, including daylight
saving transitions.

Most services have Docker health checks, although these vary from process checks
to functional probes; they are not proof of end-to-end health. Komodo gates Core startup
on a healthy MongoDB and Periphery startup on a healthy Core, so dependency
startup is based on readiness rather than container creation order.

Homepage uses an internal, read-only Docker API proxy to show container health
and resource statistics. The proxy is isolated on a private network shared only
with Homepage, permits selected Docker GET endpoints, and rejects POST requests.
Homepage also runs a local Glances instance on a separate internal-only network
for whole-host Pi metrics. It publishes no host port and has no access to the
Docker API proxy.
Service-widget credentials are mounted from ignored files under
`Homepage/secrets/` and referenced through `HOMEPAGE_FILE_*` substitutions; no
credential values belong in tracked YAML.
The Frigate widget uses a dedicated `homepage` user with Frigate's read-only
`viewer` role; it never receives the Frigate administrator password.
The Komodo widget uses a non-expiring API key owned by the dedicated `homepage`
service user. That user has only `Read` base permission on Server and Stack
resources; revoke and replace the key if the Homepage host is compromised.
The Uptime Kuma widget reads the internal `homepage` status page, which contains
the active homelab monitors and is not linked from the public dashboard.
Current NAS definitions are under `UbuntuNAS/`; live Compose paths and project
names are inventoried in `Komodo/inventory.json`. The 19 October reconciliation
replaced stale desktop deployment metadata: all 18 infrastructure projects and
27 running containers on the Pi/NAS are now covered. Do not deploy the historical
`UbuntuDesktop/` infrastructure definitions. See
`Komodo/AUDIT-2026-10-19.md` for observed health and outstanding actions.
Runtime data and credentials remain outside Git. The Homepage header reads
authenticated NAS metrics from Glances over Tailscale (the service also accepts
authenticated LAN connections). Development applications remain in their own
repositories and are not always-on infrastructure dependencies.

```sh
cd UptimeKuma
docker compose config
docker compose up -d
```

## Shared proxy network

Nginx Proxy Manager and the local web frontends share an external Docker bridge
named `proxy`. NPM routes the Tailscale-only `*.abhighosh.co.uk` hosts to Docker
service names, so Homepage, Uptime Kuma, Komodo Core, and the AdGuard web UI do
not publish management ports on the host.

Create the network once before deploying these projects on a new host:

```sh
docker network create proxy
```

NPM remains the entry point on ports 80 and 443, bound only to the host's
Tailscale address (`100.99.54.40` by default). Its direct admin port is bound
only to `127.0.0.1:81`, while `nginxproxymanager.abhighosh.co.uk` continues to
proxy to the same UI through Tailscale. AdGuard DNS binds to both the LAN and
Tailscale addresses because the tailnet routes `abhighosh.co.uk` DNS queries to
this host. Its DoT and direct HTTPS ports bind only to the LAN address
(`192.168.0.220` by default). Omada's host-mode networking is an intentional
exception. Override the defaults with `TAILSCALE_IP` or `LAN_IP` when addresses
change.

OpenWebUI runs locally on the Pi and joins the shared `proxy` network without
publishing a host port. Nginx Proxy Manager forwards
`openwebui.abhighosh.co.uk` to `http://open-webui:8080`. Its persistent data is
kept in the ignored `OpenWebUI/data/` directory. The local Ollama API is
explicitly disabled; model providers configured through OpenWebUI remain
stored in its application data.

Komodo uses an ignored `komodo/compose.env` file containing deployment-specific settings:

```sh
cd Komodo/komodo
docker compose --env-file compose.env -f mongo.compose.yaml config
docker compose --env-file compose.env -f mongo.compose.yaml up -d
```

Komodo's sensitive values are supplied as Compose secrets rather than direct
environment variables. Copy `compose.env.example` to `compose.env`, then create
the following local files under `Komodo/komodo/secrets/`:

- `database_password`
- `jwt_secret`
- `webhook_secret`
- `aws_access_key_id`
- `aws_secret_access_key`

Keep `compose.env` and the `secrets` directory out of Git. Set the directory to
mode `700`, most files to `600`, and `database_password` to `644`; MongoDB reads
that mounted file after dropping privileges, while the directory's `700` mode
still prevents other host users from traversing to it.

## Repository policy

Compose definitions and safe application configuration belong in Git. Runtime data, databases, logs, certificates, backups, and environment files do not. Those ignored files still require a separate, tested backup process.

The ntfy Git-backed Komodo stack keeps its runtime database at
`/home/abhi/Docker/Ntfy/data` by default rather than inside Komodo's disposable
repository checkout. Override `NTFY_DATA_PATH` in the Stack environment if the
host path changes.

The same server is also published on `${NTFY_LAN_IP:-192.168.0.220}:2586` for
trusted LAN clients. Echo camera alerts now use Kiosk Satellite's native
notification/camera controls, not the former ntfy-to-Echo pipeline. ntfy remains
in use for other homelab notifications. Normal HTTPS is preferred for Tailscale
and iOS clients. Topic access is controlled by runtime configuration; never
assume every topic has the same sensitivity or authorization policy.

Home Assistant follows the same pattern: its Git-backed Compose definition is
tracked under `HomeAssistant/`, while runtime configuration is kept at
`/home/abhi/Docker/HomeAssistant/config` by default. Override
`HOME_ASSISTANT_CONFIG_PATH` in the Stack environment if the host path changes.

ESPresense uses dedicated M5 ATOM Lite room nodes and the existing Mosquitto and
Home Assistant services. Its pilot inventory, reproducible Home Assistant
examples, ESPHome touchscreen plan, and optional Companion subproject are under
`ESPresense/`; Companion runtime configuration remains ignored under
`/home/abhi/Docker/ESPresense/data`.

Mosquitto is the LAN-only, authenticated MQTT broker shared by Frigate and Home
Assistant. Its Git-backed definition and ACL are tracked under `Mosquitto/`,
while its password database, client credentials and persistence data remain
ignored under `/home/abhi/Docker/Mosquitto/`. Run
`Mosquitto/bootstrap-secrets.sh` on the Pi before its first deployment.

RomM runs on `ubuntu-nas` and mounts `/srv/emulation/roms` read-only, so catalogue
access cannot modify the authoritative library. Its definition is under
`UbuntuNAS/RomM/`; database, metadata, and secrets remain ignored below
`/home/abhi/Docker/RomM/` on the NAS. Syncthing runs natively as
`syncthing@abhi.service`, with ROMs and emulator content on the NAS SSD. Saves
remain bidirectional; consumer ROM libraries are receive-only where configured.

Before committing, use `git status --short --ignored` to confirm that no sensitive or generated files are being added.

## Image update policy

Komodo should track all Pi (`Local`) and NAS Compose projects using their actual
deployed host files and project names. Automatic updates remain disabled. Review
upstream release notes before an approved update. Locally built Music Assistant,
artwork and transcoder images require source/build review rather than generic
registry replacement. Frigate remains under its disk-safety supervisor: Komodo
observation must not bypass that startup guard.

The scheduled `Global Auto Update` procedure is disabled. SprintSlide is an
active development stack and is excluded from infrastructure update polling.
Scrypted no longer uses Watchtower. Its web-server health and motion processing
are separate checks; see `UbuntuNAS/Scrypted/README.md` for targeted analysis
recovery. Its updates should be reviewed deliberately, not applied to cure every
motion or HomeKit fault.

Prefer exact image versions where upstream provides immutable release tags,
and documented major/minor or hardware-flavor tracks where a rolling channel is
required. Updating an exact tag is a source-controlled configuration change.

## Pi settings backup

The 8 November space/recovery repair is documented in
[`Maintenance/PI_BACKUP.md`](Maintenance/PI_BACKUP.md), including the sudo
installer and verification procedure. It adds pre-copy space-aware retention,
failed-copy cleanup, swap exclusion and explicit container recovery.
The installed revision stages data on the SSD with per-application pauses.

`pi-settings-backup.timer` creates a filesystem snapshot on the SD card mounted
at `/mnt/pi-backup` every Sunday at 03:30, with up to 30 minutes of randomized
delay. The two newest successful snapshots are retained. Each stateful
application group briefly pauses for a final checksummed SSD copy, then
restarts before the SD transfer/sync. Docker stays running. Recovery restarts
the originally running group even if its copy fails.

Snapshots include the root filesystem and `/boot/firmware`, while excluding
runtime virtual filesystems, selected caches/logs, and reproducible Docker
engine/image state. Reviewed named-volume data is captured separately. Voice
model/training caches are reproducible and copied online without a pause.
Later snapshots hard-link unchanged files to reduce SD usage. The private SSD
seed lives under `/var/lib/pi-settings-backup/staging` and is excluded from
its own backup.

Check the schedule and latest result with:

```sh
systemctl list-timers pi-settings-backup.timer
systemctl status pi-settings-backup.service
journalctl -u pi-settings-backup.service
```

Start an extra backup with `sudo systemctl start pi-settings-backup.service`.
Snapshot contents are ordinary files under `/mnt/pi-backup/snapshots/`; restore
individual settings with `rsync -aAXH --numeric-ids` while the affected service
is stopped. A full-system restore should be performed from rescue media onto a
fresh filesystem, followed by restoring the separate `boot-firmware` directory.

## Container update review — 1 November 2026

The read-only [container audit](Komodo/container-update-audit-2026-11-01.json)
covers all 37 discovered containers: 16 Pi, 11 NAS and 10 desktop development
containers. Eight configured tags have newer registry indexes. Pinned services
also have newer upstream releases; unchanged pinned tags do not mean current
applications. No containers were upgraded. Local HA/Hive, MA/radio, Nest
transcoder, artwork and development builds need their own base/patch review.
Prioritise backed-up maintenance windows, not unattended blanket redeployment:
especially databases, Home Assistant, NPM, camera components and MA.

### Per-device container display on Homepage (investigated, not deployed)

Use Homepage's existing native **Custom API dynamic-list** widget to call the
existing Komodo `/read` API (`ListDockerContainers`, one named server per card).
The installed Homepage v1.13.1 supports this, and the Pi/NAS API calls already
return container names, states and stats. A Devices section with Pi, NAS and
Desktop cards can show a compact status/count and a bounded container list,
linking to Komodo for the full inventory. Present an offline/sleeping desktop
as such rather than unhealthy; do not enable wake/polling as a side effect.

This reuses the existing file-backed Homepage Komodo credentials and avoids a
new monitor, Docker socket mounts or exposed remote Docker APIs. Verify a
dedicated read-only API key before deployment. The stock Komodo summary widget
is fleet-wide rather than per-host. The alternative native Glances
`metric: containers` is limited to five containers and the current Glances
instances do not have Docker access; enabling it would require extra socket-
proxy permissions/network access, so the Komodo route is preferable here.

References: [Custom API widget](https://gethomepage.dev/widgets/services/customapi/),
[Glances containers metric](https://gethomepage.dev/widgets/services/glances/),
[Komodo summary widget](https://gethomepage.dev/widgets/services/komodo/).
The [Authentik assessment](UbuntuNAS/README.md#authentik-assessment--1-november-2026-not-deployed)
records a staged SSO proposal; no proxy/authentication changes have been made.
