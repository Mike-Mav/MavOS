# Installer MavOS

## Configuration requise
| Édition | Mémoire | Disque |
|---|---|---|
| Minimal, Server, Recovery | 2 Gio | 12 Gio |
| Desktop, Security | 4 Gio (8 conseillés) | 25 Gio |

Processeur Intel ou AMD 64 bits. UEFI (Secure Boot compris) ou BIOS.

### Machine virtuelle
Pour un bureau fluide : au moins 2 processeurs, 4 Gio de mémoire et l'accélération 3D activée, avec la virtualisation (VT-x ou AMD-V) activée dans le BIOS de l'ordinateur. Sans elle, tout est émulé et reste lent, quel que soit le système. La session live est plus lente que le système installé.

## 1. Vérifier l'image
```bash
sha256sum -c mavos-1.0-server-amd64.iso.sha256
```
macOS : `shasum -a 256 FICHIER`. Windows : `Get-FileHash FICHIER`. N'utilisez jamais une image dont la somme diffère.

## 2. Créer la clé USB
**Tout le contenu de la clé est effacé.** Repérez-la avec `lsblk` (Linux) ou `diskutil list` (macOS).
```bash
sudo dd if=mavos-1.0-server-amd64.iso of=/dev/sdX bs=4M status=progress conv=fsync
```
macOS : `diskutil unmountDisk /dev/diskN`, puis `of=/dev/rdiskN bs=4m`. Windows : Rufus en mode **DD**.

## 3. Démarrer
Le menu propose d'essayer MavOS sans rien installer, de lancer l'assistant texte, un affichage de secours et le chargement en mémoire. Session live : compte `mavos`, mot de passe `live`.

## 4. Installer
- **Assistant texte** (toutes les éditions) : entrée « Installer » du menu, ou `sudo mavos install run`. Il n'écrit rien avant que vous ayez tapé `EFFACER`.
- **Assistant graphique** (Desktop, Security) : « Installer MavOS » dans le menu des applications.

Partitions créées : EFI 512 Mio, `/boot` 1 Gio, puis le reste. Options : RAID 1, LUKS2, LVM, ext4 / Btrfs / XFS, `/home` et `/var` séparés (avec LVM), swap, console série.

| Choix | Effet |
|---|---|
| LUKS2 | Phrase demandée à chaque démarrage. Perdue, les données sont irrécupérables. |
| Btrfs | Sous-volumes et `mavos backup snapshot`. |
| RAID 1 | Second disque identique : chacun peut démarrer seul. Ne remplace pas une sauvegarde. |
| LVM | Volumes redimensionnables ; nécessaire pour séparer `/home` ou `/var`. |

L'installation n'a pas besoin de réseau, sauf si vous ajoutez des rôles ou des paquets.

## 5. Installation automatisée
Créez un petit volume FAT nommé `MAVOS-CFG` contenant `answers.json`, puis ajoutez `mavos.autoinstall` à la ligne du noyau (touche `e` du menu). **Le disque désigné est effacé sans question.** On peut aussi utiliser `mavos.autoinstall=https://serveur/answers.json`.
```json
{"disk": "/dev/nvme0n1", "username": "alice", "password_hash": "$y$…", "hostname": "srv1",
 "raid_disk": null, "filesystem": "ext4", "lvm": true, "separate_var": true, "encrypt": true, "passphrase": "au moins douze caractères",
 "ssh": true, "ssh_key": "ssh-ed25519 AAAA… alice", "profile": "server", "serial_console": true, "roles": ["web"]}
```
Empreinte de mot de passe : `mkpasswd -m yescrypt`. Le fichier contient des secrets : effacez-le ensuite.

## Limites
- RAID : miroir RAID 1 de deux disques seulement (assistant texte et installation automatisée). ZFS n'est pas proposé.
- Les partitions existantes ne sont conservées que par le partitionnement manuel de l'assistant graphique.

## Après l'installation
```bash
sudo mavos update apply --security
sudo mavos security audit
mavos console open
```
