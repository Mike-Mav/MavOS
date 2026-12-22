# MavOS Minimal ISO — Validation QEMU (22/12/2026)
Host: Debian 13, QEMU 10.0.13, TCG (no KVM), 1 GiB RAM, 1 vCPU

| Test | Mode | Result | Evidence |
|---|---|---|---|
| Bootloader menu | BIOS (SeaBIOS) | PASS — "Live system (amd64)" | bios-boot.png |
| Kernel boot | BIOS | PASS — systemd messages, no panic | bios-live.png (1st) |
| Live login shell | BIOS | PASS — `user@debian:~$` auto-login tty1 | bios-live.png |
| Live login shell | UEFI (OVMF 4M) | PASS — `user@debian:~$`, kernel 6.12.122+deb13 | uefi-live.png |

Constraints: TCG emulation is slow (~110s to shell); host had ~2 GiB RAM so tests ran at 1 GiB.
NOT tested yet: installed system (no installer in this Live-only image), network/DHCP/SSH inside guest,
Desktop/Server/Security ISOs, physical hardware, Secure Boot enforcement.

Conclusion: image is a genuine bootable Live system in both firmware modes. Next: Server ISO build (same socle), then Desktop.

## Server ISO (added 22/12/2026)
- mavos-server-20261222.iso 1.3G sha256 c8d2c0d5ade436bc76ace9b199b69b907fd063dba89283cdf68784d503e3e1d4
- UEFI/QEMU: PASS — Live shell `user@debian:~$`, Cockpit web console https://10.0.2.15:9090/ (DHCP via QEMU user-net works) — see server-uefi-live.png

## Desktop ISO (22/12/2026)
- mavos-desktop-20261222.iso 3.7G sha256 fe58577d44de882590f7fb83068f2e931422025ca4162e9a45cd0b3567d53934
- Build: SUCCESS after trimming LibreOffice/Thunderbird/GIMP to post-install opt-ins (first attempt timed out / firmware-b43-installer chroot failure on retry succeeded).
- UEFI/QEMU boot: kernel+systemd progressing (Plymouth quit OK; clamav-freshclam-once FAILED - no network DB update in isolated VM, benign), screenshot at 150s still pre-login under TCG emulation. KDE login NOT yet screenshot-validated in this constrained host (1 vCPU, ~2GiB host RAM). Requires a KVM-capable retest.
