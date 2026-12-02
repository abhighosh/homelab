# ubuntu-nas

`ubuntu-nas` (`192.168.0.10`, Tailscale `100.91.21.72`) hosts the always-on
camera and emulator-repository workloads previously run on ubuntu-desktop.

- Frigate records to the dedicated HDD mounted at `/srv/frigate`; configuration
  and runtime state stay on the NVMe system disk.
- Scrypted consumes Frigate's repaired Nest stream and the camera restreams.
- Syncthing owns the emulator repository at `/srv/emulation` on NVMe.
- RomM catalogues `/srv/emulation/roms` read-only.
- Glances exposes authenticated host and Frigate-disk metrics to Homepage over
  the tailnet.
- Music Assistant serves the shared music catalogue and native Echo Sendspin
  receivers; runtime data is on the SSD at `/srv/music-assistant`.

ubuntu-desktop remains a gaming machine and Syncthing client. Static emulator
content is receive-only there, while saves and states remain send-receive.
Frigate and Syncthing are enabled systemd services; Scrypted and RomM use Docker
restart policies. Runtime data, databases, indexes, credentials, and Tailscale
state are intentionally excluded from Git.

## Authentik assessment — 1 November 2026 (not deployed)

Authentik is a reasonable fit, but “one login” needs two approaches: native
OIDC where an application supports it, and a browser-access gate for services
that do not. A forward-auth gate alone does not log a user into an application's
separate local account. Do not disable existing application authentication to
make that distinction disappear.

Recommended host: the always-on NAS, with PostgreSQL/runtime data on its SSD,
behind the existing Pi Nginx Proxy Manager. Reserve roughly 2–3 GB of headroom
and verify actual usage after the pilot; the NAS currently has about 7 GB
available memory, but also historical swap use. The Pi has capacity too, but
keeping application identity on the NAS follows the existing placement policy.
Use the current official Compose layout: server, worker and PostgreSQL, pinned
to a reviewed release. Do not add Redis from an old tutorial. At review time the
official latest GitHub release is 2026.8.5; recheck before installation.
No Docker socket mount is needed for the initial embedded-outpost pilot.
See [official installation requirements](https://docs.goauthentik.io/install-config/install/docker-compose/).

The proposed URL is `auth.abhighosh.co.uk`. Keep its ingress on the existing
Tailscale-only proxy; SSO is not a reason to expose the homelab publicly.
Use exact proxy trust addresses, HTTPS/WebSocket forwarding, no forward-auth
gate on Authentik itself, no open registration, and explicit group bindings.
Keep local emergency administrator accounts, SSH access to NPM's localhost
admin port, recovery codes, and PostgreSQL + secret-key backups. An IdP outage
must not prevent fixing the proxy/IdP or stop DNS, cameras, or household controls.

| Services | Proposed treatment |
| --- | --- |
| RomM, Open WebUI, Komodo | Native OIDC; pilot RomM first, preserve local recovery accounts and map roles explicitly. |
| Homepage | NPM forward-auth pilot for browser users; allow only the intended household/admin groups. |
| AdGuard, NPM, Omada, Uptime Kuma, Scrypted, Syncthing UI | Evaluate a browser gate individually; keep existing application login where no supported identity handoff exists. This is not necessarily full SSO. |
| Frigate | Later phase only: supported proxy identity headers need a separate security review, trusted proxy secret/ingress restrictions, and camera/API regression tests. Keep native auth initially. |
| Home Assistant, Echo kiosks, Music Assistant | Keep existing native accounts/tokens initially. HA does not document a native generic OIDC auth provider; avoid adding an unsupported auth extension merely for uniformity. |
| RTSP, HomeKit, Sendspin, Syncthing sync, MQTT, ntfy machine clients | Not browser-login flows. Preserve service-specific authentication and existing guest restrictions; do not redirect these protocols to Authentik. |

Rollout order:

1. Back up current NPM/app configs and record working local recovery paths.
2. Stand up Authentik without protecting any existing app. Configure recovery,
   MFA/passkeys/TOTP and explicit admin/household groups; test backup/restore.
3. Pilot native OIDC on RomM, test existing-user linking and least-privilege
   roles, logout, denial for unbound users, and IdP-down recovery.
4. Pilot a Homepage gate, then Open WebUI/Komodo OIDC one service at a time.
5. Check API keys, Homepage widgets, uptime probes, mobile apps, Echo owner/guest
   switching, camera alerts/streams and music before expanding coverage.
6. Use per-application NPM changes with an immediate rollback, not a wildcard
   gate across every subdomain. Preserve machine access through narrowly scoped
   authenticated endpoints; never solve breakage by exempting every LAN/API
   request or trusting spoofable identity headers.

Sources: [NPM forward-auth configuration](https://docs.goauthentik.io/add-secure-apps/providers/proxy/server_nginx/),
[RomM OIDC](https://docs.romm.app/5.4.0/administration/oidc/),
[Open WebUI SSO](https://docs.openwebui.com/troubleshooting/sso/),
[Komodo OIDC](https://komo.do/docs/setup/advanced),
[HA providers](https://www.home-assistant.io/docs/authentication/providers/),
[Frigate proxy authentication](https://docs.frigate.video/configuration/authentication/).
