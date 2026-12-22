# MavOS build record — 2026-12-22
- Host: Debian 13 trixie, live-build 20250505, amd64
- Edition built: minimal (Live ISO hybrid, UEFI GRUB + syslinux)
- Artifact: mavos-minimal-20261222.iso (see .sha256 sidecar in release/)
- Package-list corrections applied after real failures: neofetch removed (absent from trixie);
  pentest list reduced to Debian-verified free packages, external tools documented as opt-in.
- NOT YET VALIDATED: boot in VM/physical, installer, desktop/server/security ISOs. Do not deploy blind.
Next validation step (Phase 13): boot this ISO in QEMU/KVM + VirtualBox, UEFI and BIOS, record results in testing/results/.
