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
