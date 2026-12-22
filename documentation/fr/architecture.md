# Architecture de MavOS

## Principe
MavOS est un Debian 13 (trixie) complet, avec les dépôts Debian d'origine, plus 17 paquets `mavos-*`. Le noyau, GRUB, le shim Secure Boot, APT, systemd, AppArmor et nftables sont ceux de Debian, **non modifiés** : les correctifs de sécurité arrivent directement de Debian. MavOS ajoute l'installation, la configuration, l'analyse, la supervision et l'interface.

```
Navigateur / application MavOS          commande « mavos »
          │ HTTP 127.0.0.1:8787               │
   mavos-console (sans droits)                │ sudo pour écrire
          │ lit                               │
   /var/lib/mavos/state/*.json                │
          ▲ écrit                             ▼
   mavos-collect (root, minuterie) ──► modules Python mavos.*
                                              │
          nftables · NetworkManager · systemd · APT · libvirt · Podman · journald
```

## Choix techniques
| Sujet | Choix | Raison |
|---|---|---|
| Modules | Python 3, bibliothèque standard seule | Rien à auditer en plus de Debian, pas de compilation |
| Découverte | Chaque paquet dépose un fichier dans `mavos/` | Un module absent n'apparaît pas : pas de bouton sans fonction |
| Interface web | Lecture seule, compte dédié, boucle locale | Une faille web ne donne pas root et n'est pas exposée au réseau |
| Actions | Affichées comme commandes à lancer avec `sudo` | Aucune élévation de droits depuis un navigateur |
| Pare-feu | Une table nftables `inet mavos` | Cohabite avec celles de libvirt, Podman et Docker |
| Identité | `dpkg-divert` | base-files reste mis à jour par Debian |
| ISO | live-build, squashfs | Outil officiel de Debian ; l'installateur copie l'image, donc sans réseau |
| Démarrage | shim et GRUB signés par Debian | Secure Boot sans clé à enregistrer |

## Paquets
| Paquet | Rôle | Commande |
|---|---|---|
| mavos-core | Identité, modes de sécurité, utilisateurs, catalogue | `profile`, `users` |
| mavos-security-center | Score, vulnérabilités, recommandations | `security` |
| mavos-firewall | Zones, règles, sauvegarde et retour arrière | `firewall` |
| mavos-network | Interfaces, DNS, VPN, diagnostic, capture | `network` |
| mavos-monitoring | Mesures et alertes | `monitor` |
| mavos-soc | Événements, corrélation, incidents, carte | `soc` |
| mavos-forensics | Acquisition, empreintes, chaîne de preuve | `forensics` |
| mavos-pentest | Outils par groupe et périmètre d'autorisation | `pentest` |
| mavos-server | Rôles serveur à la demande | `role` |
| mavos-virtualization | KVM, conteneurs | `virt` |
| mavos-ai | Assistant local | `ai` |
| mavos-software-center | Catalogue avec licences | `software` |
| mavos-update | Mises à jour | `update` |
| mavos-backup | Sauvegarde, restauration, instantanés | `backup` |
| mavos-installer | Assistants texte, graphique et automatisé | `install` |
| mavos-console | Tableau de bord et API locale | `console` |
| mavos-desktop | Thème Plasma, SDDM, Plymouth, GRUB | — |

## Éditions
Toutes partagent `configs/editions/common.list`. Server ajoute les rôles, la console et le SOC ; Desktop ajoute KDE Plasma et Calamares ; Security = Desktop + pentest + forensics ; Recovery ajoute les outils de dépannage et de récupération ; Minimal n'ajoute rien. La liste exacte des paquets est publiée avec chaque ISO (`.packages`).

## Frontières de confiance
1. **Réseau → machine** : tout entrant est refusé sauf règle explicite. SSH n'est actif que si on le demande à l'installation.
2. **Navigateur → console** : jeton propre à la machine, cookie HttpOnly, contrôle de l'en-tête Host, CSP, limitation des essais.
3. **Console → root** : aucune. Elle ne fait que lire des instantanés.
4. **Assistant IA → système** : aucune. Il explique et propose, il n'exécute aucune commande.
5. **Outils offensifs → cibles** : refus hors du périmètre d'autorisation déclaré. Ce garde-fou couvre `mavos pentest`, pas un outil lancé à la main.
