# Utiliser et administrer MavOS

Tout passe par la commande `mavos`. `mavos --help` liste les modules installés ; `mavos MODULE --help` détaille les actions. Ajoutez `--json` après le module pour une sortie exploitable par un script.

| Module | Rôle | Exemple |
|---|---|---|
| `security` | Audit, score, historique | `sudo mavos security audit --deep` |
| `firewall` | Règles nftables | `sudo mavos firewall allow 443 --confirm 60` |
| `network` | État et configuration | `mavos network status` |
| `monitor` | Mesures, seuils, alertes | `mavos monitor alerts` |
| `soc` | Événements et incidents | `sudo mavos soc status` |
| `role` | Rôles serveur | `sudo mavos role add web` |
| `update` | Mises à jour, retour arrière | `sudo mavos update apply --security` |
| `backup` | Sauvegardes, snapshots | `sudo mavos backup create` |
| `software` | Catalogue, dépôts | `mavos software list forensics` |
| `pentest` | Tests autorisés | `mavos pentest tools` |
| `forensics` | Dossiers et preuves | `sudo mavos forensics new AFF-12 "Poste compta"` |
| `virt` | Machines, laboratoires | `mavos virt lab create labo` |
| `ai` | Assistant | `mavos ai explain tar -xzf a.tgz` |
| `profile` | Mode de sécurité | `sudo mavos profile set hardened` |
| `users` | Comptes et clés SSH | `mavos users key-add alice cle.pub` |

## MavOS Center (console web)
`mavos console open`, ou <http://127.0.0.1:8787> avec le jeton de `sudo mavos console token`. La console affiche ; elle ne modifie rien et indique la commande à lancer. Elle n'écoute que sur la machine. À distance :
```bash
ssh -L 8787:127.0.0.1:8787 alice@serveur
```

## Pare-feu
Entrée bloquée par défaut. MavOS ne gère que sa table `inet mavos`. Chaque changement est vérifié par `nft`, puis l'ancienne configuration est sauvegardée. **Par SSH, utilisez `--confirm 60`** : sans réponse, les anciennes règles reviennent.
```bash
sudo mavos firewall allow 22 --from 192.0.2.0/24
sudo mavos firewall block 203.0.113.7
sudo mavos firewall forward eth0 8080 10.0.0.5 --to-port 80
sudo mavos firewall nat 10.0.0.0/24 eth0 && sudo mavos network routing on
sudo mavos firewall backups
```

## Score de sécurité
Départ à 100, moins 25 par constat critique, 12 élevé, 5 moyen, 2 faible. Un contrôle impossible est « non vérifié » : il ne compte pas, et la couverture affichée baisse. Un bon score ne prouve pas l'absence de faille.

## Modes de sécurité
`standard`, `hardened`, `server`, `lab`, `admin`, `forensic`. Les modes `hardened` et `server` interdisent les mots de passe SSH ; MavOS refuse de les activer si aucune clé n'est installée. Le mode `forensic` met en lecture seule les disques branchés ensuite, pas ceux déjà présents.

## SOC
Sources lues chaque minute : sshd, pare-feu, fail2ban, et Suricata s'il est installé (`sudo mavos role add soc`). Règles : force brute SSH, connexion réussie après force brute, balayage de ports, alerte Suricata élevée. Conservation : 90 jours. Le pays est une **estimation** du bloc d'adresses, jamais la position de l'attaquant.

Wazuh, OpenSearch, Grafana, MISP, TheHive, Cortex et Falco ne sont pas dans Debian : `mavos software list soc` donne leur licence et leur source officielle. MavOS ne les configure pas.

## Pentest
Testez uniquement vos systèmes ou ceux couverts par une autorisation écrite.
```bash
sudo mavos pentest scope new ACME-01 --client ACME --authorization "Contrat 2026-14" --target 192.0.2.0/24 --end 2027-01-31
mavos pentest run nmap 192.0.2.10 --scope ACME-01
```
`run` refuse une cible hors périmètre ou hors dates. C'est un garde-fou : les outils restent utilisables directement.

## Forensique
`acquire` copie, relit, calcule le SHA-256 et passe la copie en lecture seule. Chaque ligne du registre contient l'empreinte de la précédente ; `verify` détecte toute modification. Un administrateur malveillant pourrait réécrire tout le registre : notez l'empreinte finale hors de la machine.

## Sauvegardes
Archive relue et vérifiée à la création. Un envoi distant est refusé sans chiffrement. La restauration se fait à part, sauf `--in-place`. **Gardez la phrase de chiffrement ailleurs que sur la machine.**

## Assistant IA
Local avec Ollama, à installer depuis le site de l'éditeur. Il n'exécute aucune commande. Vers un fournisseur distant, vos journaux ne partent qu'avec `--allow-remote`.

## Dépannage
| Symptôme | Que faire |
|---|---|
| Écran noir au démarrage | Entrée « Affichage de secours » du menu |
| Console : « jeton refusé » | `sudo mavos console token` |
| « réservé au groupe mavos-admin » | `sudo mavos users admin NOM on`, puis rouvrir la session |
| Données anciennes | `systemctl status mavos-collect.timer` |
| Accès réseau perdu après une règle | En local : `sudo mavos firewall restore FICHIER` |
| Service en échec | `systemctl --failed`, puis `journalctl -u SERVICE` |

Traces : `/var/log/mavos/actions.jsonl` (actions), `/var/lib/mavos/saved-configs/` (configurations remplacées).
