# Homelab topology/status view — proposed implementation

Reviewed 12 December 2026. Planning only: no new software, monitoring accounts,
switch settings or network scans were installed/enabled. Ubuntu Desktop was
woken with the user's approval for the health check.

## Health-check snapshot

- Pi: 17 containers running; every configured container health check healthy.
  No failed system services. Root filesystem 21% used; approximately 8.4 GiB
  memory available. Private/public DNS resolution succeeded.
- NAS: 11 containers running and healthy; no failed system services. OS SSD
  29% used and Frigate HDD 50% used. Approximately 7.3 GiB memory available.
  Around 1.7 GiB of swap is occupied but the short vmstat sample showed no
  current swapping. This is not evidence by itself of active memory pressure.
- All 10 active Uptime Kuma monitors UP. All 14 checked service HTTPS front
  ends responded with 200. A login page returning 200 is only an availability
  check, not proof of every authenticated application function.
- Frigate: all six cameras supplying approximately 5 detection-input fps;
  OpenVINO inference around 13.7 ms. No matching frame/ffmpeg errors in the
  sampled last 15 minutes. Camera stream producers present. This does not
  establish actual Apple Home recording/notification delivery.
- Scrypted: container/front end healthy; motion watchdog's current state
  online with no failures/recoveries in its current observation. Docker log
  output is intentionally disabled; this was not a complete plugin audit.
- Ubuntu Desktop: woke successfully through the NAS relay. SSH and Steam
  Remote Play TCP 27036 listening; NVIDIA 620.73.04 responds; Syncthing active.
  No failed system units. OS disk 16% used, games SSD 84% used (147 GiB free).
  The abhi user session has a failed firmware-updater notification helper:
  org.freedesktop.Notifications is absent. Not changed during this audit.
  Existing idle-suspend/SSH-inhibitor services remain enabled; no forced sleep.
- Pi and NAS host Ethernet links: 1000 Mb/s, full duplex. Desktop also reports
  1000 Mb/s/full duplex. Pi-to-NAS sample: 20/20 replies, mean 0.212 ms.
- Omada: SG2210P 192.168.0.27 SFP port 9 is up at 1000 Mb/s/full duplex,
  forwarding, and identifies SG2008P 192.168.0.230 port 4 as its LLDP peer.
  Peer port 4 is likewise up at 1000 Mb/s/full duplex and forwarding. This
  corroborates the fibre/converter uplink path; do not infer the physical
  optical endpoints or room from a stale device name alone.
- NAS Ethernet RX/TX/CRC error counters zero. Historical missed receives 5282
  did not increase between samples; dropped-packet counters are cumulative
  host counters, not proof of an optical fault. No optical power/temperature
  readings or full-bandwidth throughput certification obtained.

## What the view should show

One hierarchical, flowchart-style map, with collapsible/filterable sections:

1. Internet/router, switches, fibre/converter link, APs and actual host links.
2. Pi, NAS and Ubuntu Desktop, with services grouped beneath their real host.
3. Service dependencies as distinct relationships, not mistaken for physical
   cables: DNS, reverse proxy, MQTT, database/storage and upstream providers.
4. Live status and last-check time, with separate unknown/stale, degraded,
   asleep and down states. A running container is not necessarily a healthy
   application; a healthy Music Assistant process does not prove Spotify works.
5. Click-throughs to existing Homepage, Komodo, Kuma, Omada and service UIs.
   Cameras/Echos can be collapsed by room to keep the overview readable.

## Options investigated

### Preferred visual pilot: Circuit Breaker

Purpose-built hardware/compute/services/dependencies topology with native
HTTP/TCP/ICMP/DNS monitoring and Docker discovery. Published release checked:
v0.4.7. Discovery is explicitly beta; documentation can describe functionality
newer than a pinned release. Validate required features against that release
before adopting it. No verified native Omada or Uptime Kuma integration was
established in this research; do not promise automatic import of either.

Its single-container distribution includes multiple internal services
(Postgres, Redis, NATS, application/workers and nginx). It is not a tiny static
dashboard. Measure idle/load costs and reject or reduce scope if disproportionate.

Sources:
- https://github.com/BlkLeg/CircuitBreaker
- https://blkleg.github.io/CircuitBreaker/topology-map/
- https://blkleg.github.io/CircuitBreaker/discovery/
- https://blkleg.github.io/CircuitBreaker/installation/docker-compose/

### Alternative: NetAlertX

More network-discovery oriented, with documented Omada OpenAPI import, topology
tree, Docker discovery and service/web checks. Its Docker plugin attaches
container lists to existing host details. Ordinary bridge/host-network containers
do not automatically become individual topology devices, which is a limitation
for the requested all-services flowchart. Suitable if automatic network inventory
is more important than a single complete service dependency diagram.

Sources:
- https://docs.netalertx.com/NETWORK_TREE/
- https://docs.netalertx.com/plugins/omada_sdn_openapi/
- https://docs.netalertx.com/plugins/dockerdisc/

### Alternative: LibreNMS

Strong established SNMP/LLDP topology and interface history; preferable if the
primary objective becomes switch-port/optics fault diagnosis. More monitoring
infrastructure and manual service modelling than needed for an initial homelab
map. https://docs.librenms.org/Extensions/Network-Map/

## Staged implementation plan (requires approval)

1. Confirm physical switch/converter/room assignments from Omada plus user
   confirmation where required. Preserve unknown edges as unknown: do not
   infer cables from a shared subnet or unlabelled ping reachability. Export a
   reviewed inventory of host, service, URL and dependency identifiers.
2. Deploy a pinned Circuit Breaker pilot on the NAS SSD, using reviewed Compose
   files in this repository, a dedicated data directory and private secrets.
   Route access through existing NPM with authentication and existing private
   LAN/Tailscale policy. Do not publish Docker APIs or management ports publicly.
3. Begin with the router, the confirmed fibre uplink, Pi, NAS and desktop plus
   Home Assistant, Frigate, Scrypted and Music Assistant. Enter physical links
   manually where the release cannot reliably discover them. Populate host
   container inventory through tightly restricted read-only Docker API proxies;
   evaluate the existing Pi proxy before reuse and a NAS equivalent. Do not
   mount a raw Docker socket into the map app, even with a read-only bind.
   Validate multi-host sources in the pinned version; use documented manual
   import if not supported rather than granting broader host privileges.
4. Start with one check per host/service every 60 seconds and container inventory
   every 5 minutes. Disable broad/aggressive recurring scans, auto-merge and
   duplicate notifications. Keep Kuma as the current alerting source; use a
   supported integration only if verified, otherwise reuse the monitor targets
   for lightweight map checks and link to Kuma history. Model desktop sleep
   separately from failure and never wake it just to poll it.
5. For live fibre/interface metrics, prefer a supported read-only Omada/OpenAPI
   account or SNMPv3 if supported and already available. Enabling new access
   requires separate configuration approval. Poll port speed/up/down, loss,
   latency and error-counter deltas; expose optical DDM only if the actual
   module/converter/switch supports it. Never label a configured 1 Gbps value
   as measured throughput or optical health.
6. Acceptance test: correct host/service grouping; visible stale vs down states;
   sleeping desktop not alarming; failed test-service probe reflected on map;
   stopped container not confused with a failed discovery run; persistence
   after restart; no scan/playback impact. Simulate a link's status input rather
   than unplugging the production fibre. Record resource use before expanding.
7. If satisfactory, add the remaining services/APs/Echos/cameras and a Homepage
   Network Map link. Back up inventory, positions, database and required secret
   keys. Commit/push reviewed configuration when requested. Rollback is stopping
   the separate pilot and removing its link, with existing monitoring untouched.

If the pilot proves too heavy, unstable, or cannot show the required per-service
live state, stop there and reconsider NetAlertX (network-first) rather than
building an unrequested custom monitoring framework.
