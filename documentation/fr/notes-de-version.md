# Notes de version

## 1.0 « Sentinel »
Première version construite à partir de paquets MavOS réels. Les ISO publiées auparavant (`20261222`) étaient des images Debian live sans installateur ni composant MavOS : ne les utilisez pas.

### Contenu
- Base Debian 13 « trixie », noyau et correctifs de Debian.
- 17 paquets `mavos-*` et cinq éditions : Minimal, Server, Desktop, Security, Recovery. Chaque ISO démarre en session live.
- Installation en assistant texte, graphique (Calamares) ou automatisée ; UEFI, Secure Boot, BIOS ; LUKS2, LVM, RAID 1 ; ext4, Btrfs, XFS.

### Corrections du 24 décembre 2026
Le système était lent, surtout en session live et en machine virtuelle.
- Image compressée en zstd et non plus en xz : lecture bien plus rapide, pour environ 7 % de taille en plus sur Desktop.
- Langue française et caches préparés dans l'image, au lieu d'être recalculés à chaque démarrage live.
- Outils `mavos` précompilés ; chaque commande ne charge que son module.
- Mémoire d'échange compressée (zram) : une mémoire pleine ne bloque plus aussitôt la machine.
- Sans carte 3D utilisable, flou, transparence et animations sont coupés. Avec une carte 3D, rien ne change.
- En session live seulement, pas de mise à jour, d'antivirus à télécharger ni d'analyse complète du disque. Le système installé les garde ; ses analyses AIDE et Lynis passent après vos programmes.
- KDE Connect n'est plus installé d'office : `sudo apt install kdeconnect` le remet.

### Non inclus, et pourquoi
| Demande | État |
|---|---|
| ZFS à la racine, autres niveaux de RAID | Non proposé. ZFS demande un module compilé hors du noyau Debian signé. |
| Installation par le réseau (PXE) | Non fournie. Le fichier de réponses peut être lu en HTTPS. |
| ISO « SOC » séparée | Le module SOC est dans Server, Desktop et Security. |
| Wazuh, OpenSearch, TheHive, Cortex, MISP, Falco, Grafana | Au catalogue avec licence et source officielle ; non intégrés ni configurés. |
| Burp Suite, Nessus, Metasploit et autres outils absents de Debian | Au catalogue ; à installer depuis l'éditeur. |
| Proxmox VE | Distribution distincte ; non intégrée. |
| ARM64 | Non construit. |
| Interface en anglais | L'interface est en français ; un guide anglais est fourni. |
| Dépôt APT public signé | Les scripts existent ; aucune clé ni hébergement n'est en place. Les paquets `mavos-*` ne se mettent donc pas encore à jour par APT. |

Les essais réalisés et leurs limites : [testing/RESULTATS.md](../../testing/RESULTATS.md).
