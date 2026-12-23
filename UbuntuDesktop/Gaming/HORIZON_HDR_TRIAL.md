# Archived: Horizon HDR trial — 22–23 December 2026

Historical test results only, not the current Steam Link setup. The host
rendered HDR but the Deck received SDR. Both trial configurations were reverted.

## Findings

- Horizon Forbidden West (Steam app `2420110`) exposed HDR with GE-Proton
  11-19 and native Wine Wayland. The initial launch selected the Intel Arc
  A310; selecting the RTX 3080 for DXGI and D3D12 enabled HDR10 and DLSS.
- Steam captured PipeWire NV12 and encoded HEVC in BT.709. The Deck's X11
  client rendered in sRGB. Forcing Wayland for Steam Link stalled startup;
  keeping Qt on X11 allowed connection but produced a blank screen and the
  Vulkan renderer still reported sRGB. Do not reuse those overrides.

## Rollback record

The Deck Flatpak override was restored and verified byte-for-byte. Steam's
per-game tool was returned to Proton 9 and trial launch options removed.
The upgraded prefix (11.0-100) was left in place to protect newer saves;
the original archive contains 9.0-203. No game launch was tested during
rollback. Preserve newer saves before any future prefix restoration.

Backup locations recorded at the time of the trial:

- `/home/gaming/.local/share/emudeck-backups/horizon-hdr-20261222T233444Z/`.
- `/home/gaming/.local/share/emudeck-backups/horizon-hdr-gpu-20261222T234057Z/`.
- `/home/deck/.local/share/homelab/steamlink-hdr-wayland-20261222T234734Z/`.
- `/home/gaming/.local/share/emudeck-backups/horizon-hdr-config-restored-20261223T002035Z/`.
