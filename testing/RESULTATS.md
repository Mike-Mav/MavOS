# Essais réalisés

État au 23 décembre 2026. Chaque ligne « réussi » a été exécutée, pas déduite. Les essais en machine virtuelle ont eu lieu sous QEMU **en émulation logicielle** (aucun KVM sur la machine de construction) : ils prouvent le fonctionnement, pas les performances.

La colonne « ISO » dit si l'essai a porté sur la dernière image construite de l'édition ou sur une image antérieure. Les ISO Desktop et Security n'ont pas été reconstruites depuis les dernières corrections du code.

## Automatiques, sans machine virtuelle

| Essai | Résultat |
|---|---|
| Tests unitaires et de non-régression (`testing/run-unit.sh`) | 67 / 67 |
| `shellcheck` sur les scripts | un avertissement, dans un script archivé (`documentation/archive/`) |
| Contrôle interne de chaque ISO à la construction (composants présents, aucun service serveur activé) | réussi, 5 éditions |

## Machines virtuelles

| Édition | Essai | Résultat | ISO |
|---|---|---|---|
| Server | Installation automatisée UEFI, LUKS2, LVM, puis démarrage du disque seul avec **Secure Boot** ; rôles web et base de données, mises à jour depuis les dépôts signés Debian | 39 / 39 | dernière |
| Server | Installation BIOS, RAID 1, Btrfs, puis démarrage avec **un seul des deux disques** | 26 / 26 | antérieure |
| Minimal | Installation automatisée UEFI, XFS, extinction sans intervention, puis démarrage du disque | 20 / 20 | dernière |
| Recovery | Démarrage live UEFI | 13 / 13 | dernière |
| Security | Démarrage live UEFI ; cible hors périmètre **refusée** ; preuve forensique altérée **détectée** | 24 / 24 | dernière construite |
| Desktop | Démarrage live avec Secure Boot ; installation graphique UEFI + LUKS2 menée jusqu'à « Installation terminée » | réussi | dernière construite |

## Défauts connus, non corrigés

- Session live Desktop : l'icône **MavOS Center n'ouvre rien**. L'utilisateur live ne peut pas lire le jeton de la console, et l'erreur n'apparaît que dans un terminal.
- Firefox s'affiche en anglais, avec son écran d'accueil.

## Non essayé

- Démarrage du Desktop installé par l'installateur graphique (écran de connexion, session, MavOS Center).
- Corrections de l'installateur graphique (légendes des partitions, fond du diaporama, veille désactivée en live) : écrites, pas encore vues dans une ISO.
- Assistant d'installation en mode texte, utilisé à la main.
- Workflow GitHub Actions.
- VirtualBox, VMware, Proxmox et matériel physique.
