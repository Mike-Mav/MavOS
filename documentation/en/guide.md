# MavOS guide

The command-line and web interfaces are in French. This page covers the essentials in English.

## Verify and write the image
```bash
sha256sum -c mavos-1.0-server-amd64.iso.sha256
sudo dd if=mavos-1.0-server-amd64.iso of=/dev/sdX bs=4M status=progress conv=fsync   # erases the USB drive
```
Live session: user `mavos`, password `live`.

## Install
Pick "Installer (assistant texte)" in the boot menu, or run `sudo mavos install run`. Nothing is written until you type `EFFACER` (erase). Desktop and Security also ship a graphical installer. Supported: UEFI, Secure Boot, BIOS, two-disk RAID 1 (text and unattended only), LUKS2, LVM, ext4, Btrfs, XFS. Not offered: ZFS, other RAID levels.

Unattended: put `answers.json` on a FAT volume labelled `MAVOS-CFG` and add `mavos.autoinstall` to the kernel command line. **The selected disk is erased without prompting.** See the [French guide](../fr/installation.md) for the keys.

## Everyday commands
```bash
sudo mavos security audit            # local audit, score, fixes
sudo mavos update apply --security   # security updates, with a config backup first
sudo mavos firewall allow 22 --from 192.0.2.0/24 --confirm 60   # reverts unless confirmed
sudo mavos role add web              # install a server role and open its ports
sudo mavos soc status                # events and incidents
sudo mavos backup create             # verified backup
mavos console open                   # local web console, 127.0.0.1:8787
```

## Know before you rely on it
- Test only systems you own or are authorized in writing to test.
- The score covers the listed checks only. Checks that could not run are shown and not counted.
- IP geolocation is an estimate of the address block, not of the attacker.
- The AI assistant never runs commands.
