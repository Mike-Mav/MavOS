# MavOS — Guide d'installation
1. Vérifiez l'image : `sha256sum -c mavos-*.iso.sha256` (voir 04-verification-usb.md).
2. Gravez sur clé USB (≥8 Go, données effacées) ou testez en VM (KVM/VirtualBox/VMware, 4 Go RAM min., 25 Go disque).
3. Démarrez en UEFI (recommandé) ; BIOS Legacy supporté sur les images hybrides.
4. Mode Live : testez le bureau et les outils sans rien installer.
5. Installation : choisissez Desktop / Server / Minimal / Security, partitionnement automatique ou manuel, chiffrement LUKS2 + LVM/Btrfs si disponible.
6. Après installation : mettez à jour (`sudo apt update && sudo apt full-upgrade`), lancez le Security Center, activez nftables/fail2ban si ce n'est pas fait.
