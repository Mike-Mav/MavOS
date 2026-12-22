# MAVOS — Advanced Cybersecurity & Server Operating System
**Secure. Analyze. Defend. Control.**

MavOS is a Debian Stable-based distribution for professional cybersecurity, pentesting (authorized only), SOC, forensics, sysadmin and server roles. It is NOT a themed Debian: it ships its own metapackages, artwork, `live-build` configurations, installer profiles, hardening defaults and internal API.

## Layout (Phase 1–2 delivered in this tree)
- `build/` — reproducible `live-build` configs + `build-iso.sh`
- `configs/package-lists/` — curated, licence-separated package lists
- `packages/` — MavOS metapackages (`mavos-core`, `mavos-desktop`, …)
- `applications/mavos-security-center/` — functional local audit CLI (no fake data: reads real system state)
- `branding/` — official logo (SVG source)
- `documentation/` — FR/EN guides, verification, USB procedure
- `testing/` — validation checklist & smoke tests
- `tools/verify/` — SHA-256 generation/verification helpers

## Build an ISO (on Debian/Ubuntu with root)
```bash
sudo apt update && sudo apt install live-build debootstrap xorriso syslinux-utils isolinux grub-pc-bin grub-efi-amd64-bin
./build/build-iso.sh minimal   # smallest bootable proof
./build/build-iso.sh desktop   # KDE Plasma edition
./build/build-iso.sh server    # headless server edition
./build/build-iso.sh security  # desktop + pentest tools
sha256sum -c release/*.sha256
```
Artifacts land in `release/` with `.sha256` sidecars. Test in KVM/QEMU/VirtualBox before any physical install. See `documentation/fr/04-verification-usb.md`.

## Principles
No destructive action without explicit confirmation · no offensive tool runs without an authorization scope · no service enabled by default unless the profile requires it · proprietary tools (Burp Suite Pro, Nessus, etc.) are never bundled — only free/community editions or install-time opt-ins respecting their licences.

## Status
Phase 1 (architecture) + Phase 2 (build system & first ISOs) are in this tree. Phases 3–15 (installer, KDE theming, Security Center GUI, SOC stack, hardened profiles, hardware QA) proceed incrementally per `documentation/ROADMAP.md` — nothing is marked done until tested.
