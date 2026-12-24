# Essais réalisés

État au 24 décembre 2026. Chaque ligne « réussi » a été exécutée, pas déduite. Les essais en machine virtuelle ont eu lieu sous QEMU **en émulation logicielle** (aucun KVM sur la machine de construction) : ils prouvent le fonctionnement, pas les performances.

Les cinq ISO ont été reconstruites le 24 décembre pour corriger la lenteur du système. Sauf mention contraire, les essais portent sur ces images.

## Automatiques, sans machine virtuelle

| Essai | Résultat |
|---|---|
| Tests unitaires et de non-régression (`testing/run-unit.sh`) | 72 / 72 |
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
| Desktop | Session live avec Secure Boot : MavOS Center affiche les données réelles, Firefox en français, installateur lisible | vérifié à l'écran, sur une image antérieure |
| Desktop | Installation graphique UEFI sans chiffrement, puis deux démarrages du disque avec Secure Boot : connexion, bureau, MavOS Center ; aucun service en échec, protections actives, composants live retirés | vérifié à l'écran et par commandes |
| Desktop | Installation graphique UEFI + LUKS2, puis démarrage du disque avec Secure Boot : phrase secrète, connexion, bureau, MavOS Center | vérifié à l'écran, sur une image antérieure |

## Vitesse, avant et après

Édition Desktop en session live, 4 Go de mémoire, sans carte 3D, mêmes conditions pour les deux images. L'émulation multiplie tous les temps : seul le rapport entre les colonnes compte.

| Mesure | Avant | Après |
|---|---|---|
| Lire les bibliothèques de Firefox et du bureau depuis l'ISO | 39 s | 11 s |
| Démarrage jusqu'à l'écran | 93 s | 78 s |
| Une commande `mavos` (état du pare-feu) | 2,8 s | 0,9 s |
| Collecte de MavOS Center, chaque minute | 6,0 s | 4,9 s |
| Calcul consommé par la session en 5 min | 176 s | 138 s |
| Mémoire utilisée au repos | 1574 Mo | 1154 Mo |
| Mémoire d'échange compressée (zram) | aucune | 1956 Mo |

Les lectures et les deux commandes sont des moyennes de trois passages, lecture sans cache ; les autres lignes viennent d'une session par image.

## Non essayé

- Assistant d'installation en mode texte, utilisé à la main.
- Workflow GitHub Actions.
- VirtualBox, VMware, Proxmox et matériel physique.
