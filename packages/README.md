# MavOS metapackages (build with dpkg-deb --build <pkg> <pkg>.deb)
- mavos-core — hardening baseline (above)
- mavos-desktop — KDE Plasma profile (depends: plasma-desktop, sddm, network-manager, …)
- mavos-server — headless server base; role sub-metapackages: mavos-server-web/db/mail/vpn/soc/dns/infra/virt (each opt-in)
- mavos-pentest — free pentest toolset (see pentest-free.list); never enables exploits automatically
- mavos-soc — Wazuh/OpenSearch/Suricata/Zeek/Grafana/Prometheus integration (opt-in, heavy — docs in documentation/)
- mavos-forensics, mavos-virtualization (qemu-kvm, libvirt, podman), mavos-monitoring (prometheus, grafana, node-exporter, netdata), mavos-ai (ollama opt-in, local-first)
Each metapackage is independently installable/removable — no monolith.
