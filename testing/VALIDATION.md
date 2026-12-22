# MavOS validation matrix (Phase 13) — nothing ships untested
Boot (UEFI + BIOS) · Install (auto/manual/LUKS2/LVM/Btrfs/RAID) · Network/DNS/DHCP/SSH · Firewall ruleset reload · Users/sudo · apt update/upgrade · Kernel · Drivers (Intel/AMD/NVIDIA, Wi-Fi/BT) · KVM/libvirt/Podman smoke · Pentest tool smoke (nmap --version etc., local lab only) · SOC ingestion smoke · Backup/restore drill · Security Center audit.
Targets: KVM/QEMU, VirtualBox, VMware, Proxmox, physical hardware.
Record each run in testing/results/ with ISO hash + date + tester.
