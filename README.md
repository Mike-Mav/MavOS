# MavOS
**Secure. Analyze. Defend. Control.**

MavOS est une distribution Linux installable pour l'administration de serveurs et la cybersécurité, construite sur Debian 13 « trixie » (amd64). Elle garde les dépôts, le noyau et les mises à jour de sécurité de Debian et y ajoute 17 paquets : installateur, pare-feu, audit de sécurité, supervision, SOC, forensique, pentest encadré, rôles serveur, sauvegardes, virtualisation, assistant local et console web.

> **Ce qui est testé et ce qui ne l'est pas** est tenu à jour dans [testing/RESULTATS.md](testing/RESULTATS.md). Lisez-le avant toute mise en production.

## Éditions
| Édition | Pour | Contenu |
|---|---|---|
| Minimal | Base légère | Socle, pare-feu, audit, supervision, sauvegarde |
| Server | Serveurs | + rôles à la demande, console web, SOC |
| Desktop | Poste de travail | + KDE Plasma aux couleurs de MavOS, installateur graphique |
| Security | Analystes, pentesters | Desktop + outils de test et de forensique |
| Recovery | Dépannage | Outils de réparation et de récupération |

## Télécharger
Les cinq ISO de MavOS 1.0 et leurs fichiers `.sha256` sont dans le [dossier Google Drive MavOS 1.0](https://drive.google.com/drive/folders/1dzGqNBZsoCvt_tvrmRKaqV0h1glQFsPC).

| Fichier | Taille | SHA-256 |
|---|---|---|
| `mavos-1.0-minimal-amd64.iso` | 805 Mo | `0071a2a3dd7a2435f7a8c009c45f0301e9e9ba8ec27f10676e7904d95c47d574` |
| `mavos-1.0-server-amd64.iso` | 815 Mo | `4d1009ff1b9c24b6cd6f6adb135d73093d16ad03cf4429c79ebe5a5e0221641a` |
| `mavos-1.0-desktop-amd64.iso` | 2,5 Go | `970b38ba9516e96ee779eb923adab03bf39d29741b8f2b8cbabfffa74b974886` |
| `mavos-1.0-security-amd64.iso` | 2,7 Go | `f7406b8098fb38eeda9e044778841cb29cb9f2099f8dce26b830eaab0fa6429f` |
| `mavos-1.0-recovery-amd64.iso` | 812 Mo | `3b0e3c6c0160ba8365ea6a7ebdef22d22e28ad218bc24632a450841a47ab70f5` |

Placez l'ISO et son fichier `.sha256` dans le même dossier, puis vérifiez l'image avant de l'écrire sur une clé USB :
```bash
sha256sum -c mavos-1.0-server-amd64.iso.sha256
```

## Construire une ISO
Depuis Debian ou Ubuntu, avec 15 à 30 Gio libres :
```bash
sudo apt install debootstrap debian-archive-keyring git python3
```
```bash
sudo build/in-debian.sh server
```
L'image, sa somme SHA-256 et la liste de ses paquets arrivent dans `release/`.

## Documentation
| Français | English |
|---|---|
| [Installer](documentation/fr/installation.md) (clé USB, vérification, automatisation) | [Guide](documentation/en/guide.md) |
| [Utiliser et administrer](documentation/fr/utilisation.md) | |
| [Architecture](documentation/fr/architecture.md) | |
| [Développer](documentation/fr/developpement.md) (API, modules, tests) | |
| [Notes de version](documentation/fr/notes-de-version.md) | |

## Règles du projet
- Rien n'est affiché comme fonctionnel sans l'être : un module non installé n'apparaît pas, une donnée absente est dite absente.
- Aucune action destructrice sans confirmation, aucune configuration critique remplacée sans sauvegarde.
- Aucun service serveur actif sans demande ; la console n'écoute que sur la machine.
- Outils offensifs : uniquement sur vos systèmes ou avec une autorisation écrite.
- Logiciels propriétaires : jamais inclus. Le catalogue indique leur licence et leur site officiel.

## Licences
Le code de MavOS et les licences des composants sont décrits dans [configs/copyright](configs/copyright). MavOS n'est pas affilié au projet Debian.
