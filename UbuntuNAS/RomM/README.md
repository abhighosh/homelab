# RomM on ubuntu-nas

RomM catalogues the NAS-owned emulator repository at `/srv/emulation/roms`.
The library is mounted read-only, so RomM cannot rename, upload, or delete
files shared to gaming clients by Syncthing.

Runtime state and secrets live below `/home/abhi/Docker/RomM` on the NAS. The
existing database, assets, resources, configuration, and secrets are migrated
from ubuntu-desktop rather than regenerated.

RomM listens only on `127.0.0.1:8080`. Persistent Tailscale Serve forwards
tailnet TCP port 8080 to that listener, and Nginx Proxy Manager forwards
`romm.abhighosh.co.uk` to `100.91.21.72:8080`. Do not expose MariaDB.

The persistent `data/config/config.yml` contains the existing EmuDeck catalogue
exclusions and must be retained during migration.

## Upgrade to 5.4.1 — 2 November 2026

Upgraded RomM from 5.2.0 to 5.4.1; MariaDB remains on 11.4. The runtime
configuration was migrated from `filesystem.roms_folder` / `firmware_folder`
to `filesystem.structure.default: "roms/{platform}/{game}"` and
`filesystem.structure.firmware: "bios/{platform}"`. All existing exclusions,
emulator settings, scan settings and hash-calculation settings were preserved.

Scan and web-server workers are explicitly limited to one to preserve the
previous resource footprint on the N150. The health-check startup grace is
25 minutes for database migrations; successful checks still mark it healthy
immediately. This upgrade's migrations completed in approximately 14 seconds.

Verified after upgrade: healthy container, public web endpoint HTTP 200,
database table checks OK, and unchanged counts of 85 ROMs, 173 platforms,
one user, one save and three states. The ROM library remains read-only.
Authenticated game launching was not tested as part of the maintenance.

NAS-only backups are in
`/home/abhi/Docker/RomM/backups/pre-5.4.1-20261102/` (excluded from Git):

- `compose.yaml`: previous 5.2.0 deployment.
- `romm-final.sql.gz`: stopped-application database dump immediately before migration.
- `app-data.tar.gz`: previous configuration, assets, resources and Redis data.
- `romm.sql.gz`: earlier consistent database dump, also retained.

Rollback requires stopping RomM and restoring the matching pre-upgrade database
and application data before using the old compose file. Do not simply downgrade
the image against the migrated database. Retain the old image and backups until
normal browsing and game launching have been confirmed.
