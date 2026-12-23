# Essais réalisés

État au 23 décembre 2026. Chaque ligne « réussi » a été exécutée, pas déduite. Les essais en machine virtuelle ont eu lieu sous QEMU **en émulation logicielle** (aucun KVM sur la machine de construction) : ils prouvent le fonctionnement, pas les performances.

Les cinq ISO ont été reconstruites à partir du même code. Sauf mention contraire, les essais portent sur ces images.

## Automatiques, sans machine virtuelle

| Essai | Résultat |
|---|---|
| Tests unitaires et de non-régression (`testing/run-unit.sh`) | 68 / 68 |
| `shellcheck` sur les scripts | un avertissement, dans un script archivé (`documentation/archive/`) |
| Contrôle interne de chaque ISO à la construction (composants présents, aucun service serveur activé) | réussi, 5 éditions |

## Machines virtuelles

| Édition | Essai | Résultat |
|---|---|---|
| Server | Installation automatisée UEFI, LUKS2, LVM, puis démarrage du disque seul avec **Secure Boot** ; rôles web et base de données, mises à jour depuis les dépôts signés Debian | 40 / 40 |
| Server | Installation BIOS, RAID 1, Btrfs, puis démarrage avec **un seul des deux disques** | 26 / 26, sur une image antérieure |
| Minimal | Installation automatisée UEFI, XFS, extinction sans intervention, puis démarrage du disque | 20 / 20 |
| Recovery | Démarrage live UEFI | 13 / 13 |
| Security | Démarrage live UEFI ; cible hors périmètre **refusée** ; preuve forensique altérée **détectée** | 25 / 25 |
| Desktop | Session live avec Secure Boot : MavOS Center affiche les données réelles, Firefox en français, installateur lisible | vérifié à l'écran |
| Desktop | Installation graphique UEFI + LUKS2, puis démarrage du disque avec Secure Boot : phrase secrète, connexion, bureau, MavOS Center | vérifié à l'écran, sur une image antérieure |

Le démarrage de Minimal a d'abord échoué parce que QEMU s'est arrêté (signal 11) ; relancé sans changement, il passe.

## Non essayé

- Assistant d'installation en mode texte, utilisé à la main.
- Workflow GitHub Actions.
- VirtualBox, VMware, Proxmox et matériel physique.
