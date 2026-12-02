# NAS Komodo agent

Enrolled against Core **2.2.0**, currently running on the Pi. The agent version is
pinned to match. `compose.yaml` publishes no ports; it connects outbound over
the tailnet through `https://komodo.abhighosh.co.uk`. General host/container
terminals are disabled. Docker management still gives this trusted agent
root-equivalent control of the NAS: protect the Core administrator account.

The Core public key is pinned in ignored `keys/core.pub`; the agent's private
identity stays in the same ignored directory. Never copy the Pi agent's private
key to the NAS. Each host requires its own identity.

## Enrollment

1. Place this directory under `/home/abhi/Docker/UbuntuNAS/Komodo` on the NAS.
2. Copy the Pi Core's `/config/keys/core.pub` to the NAS `keys/core.pub`.
3. Register `ubuntu-nas` through the supported Komodo API/UI, using either
   the NAS agent's public key or a short-lived onboarding key. Do not change
   the Komodo database directly.
4. Start only this new project with `docker compose up -d --pull never`.
5. Confirm the **Server** reports OK and lists all NAS containers. Process-only
   container health is not sufficient proof of Core connectivity.

Enrollment was completed on 19 October 2026 through `CreateServer` and
`UpdateServerPublicKey`, using the public key read from this new agent over
trusted SSH. The Server reports OK, the agent reports healthy, and Komodo sees
all 11 NAS containers across seven projects. See `../../Komodo/inventory.json`.

This Ubuntu host cannot run Docker exec/AppArmor transitions with host `/proc`
mounted read-only. The host `/proc` mount was therefore **omitted**, not changed
to writable. CPU/memory and both disk metrics were verified through Komodo;
process/network visibility can be container-scoped. Use Glances/SSH for a full
host-process/network audit. No extra privilege or AppArmor exemption was added.

## Management boundaries

Import running projects with their actual Compose **project names** and existing
host paths. This requires no service redeployment. Do not point migrated services
at `UbuntuDesktop/` or at a stale Git checkout. Keep auto-update disabled.

Frigate is **monitoring only**: `frigate-stack.service` and its verifier own
startup and recovery. A normal Compose deploy could bypass the missing-disk
protection. All four camera containers are in one observed Stack. The Stack has
a failing pre-deploy hook and a prominent description to prevent ordinary Deploy
from bypassing the guard. This is an operational guardrail, not a security
boundary: an administrator can still directly start/stop containers. Use the
documented host-controlled maintenance workflow for upgrades.

Syncthing is a native systemd service, not a container. Keep it native; a move
into Docker just to make it appear in Komodo would add migration risk without
improving synchronization.

Locally built Music Assistant and artwork images have no upstream registry
digest at their local image names. Track health/builds but do not repeatedly
poll these names for registry updates. Their upstream/source upgrades require
manual review and a local rebuild.
