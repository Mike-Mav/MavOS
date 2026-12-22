# MavOS Roadmap — 15 phases (per specification §31)
| Phase | Scope | Status |
|---|---|---|
| 1 | Debian architecture & MavOS core | **Delivered: layout, metapackages, package-list policy** |
| 2 | Build system & first ISOs (live-build) | **Delivered: configs + scripts; build run in CI/QA** |
| 3 | Installer (graphical/text/automated, LUKS2, LVM/Btrfs) | Next — based on Debian Installer preseed + Calamares evaluation |
| 4 | KDE Plasma environment & branding | Branding/logo delivered; Plasma theming next |
| 5 | Security Center | CLI audit engine delivered; GUI next |
| 6 | Pentesting Toolkit integration | Package lists curated; tool-by-tool QA next |
| 7 | SOC (Wazuh/OpenSearch/Suricata/Zeek/TheHive/MISP/Grafana) | Architecture documented; services opt-in only |
| 8 | Server edition roles | Role profiles documented; metapackages next |
| 9 | Network Manager + nftables firewall | Design + default ruleset spec delivered |
| 10 | Virtualization (KVM/libvirt/Podman) | Package lists; lab templates next |
| 11 | MavOS AI (local-first Ollama, no auto-exec) | Design delivered; integration next |
| 12 | Hardening (AppArmor, auditd, LUKS2, Secure Boot) | Baseline in configs; CIS/Lynis validation next |
| 13 | Hardware/virtual QA | Test matrix in `testing/` |
| 14 | Optimisation | — |
| 15 | Final ISO production + signed checksums | After Phase 13 sign-off |
