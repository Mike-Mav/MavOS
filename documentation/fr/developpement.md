# Développer MavOS

## Structure
| Dossier | Contenu |
|---|---|
| `packages/mavos-*/DEBIAN` | Métadonnées et scripts du paquet |
| `packages/mavos-*/root` | Fichiers installés, à leur emplacement final |
| `configs/editions` | Paquets de chaque ISO |
| `configs/hooks`, `configs/grub` | Contrôles pendant la construction, menu de démarrage |
| `build` | Construction des paquets, du dépôt et des ISO |
| `branding` | Sources SVG ; `node branding/render.js` produit les PNG |
| `testing` | Tests unitaires, paquets Debian, machines QEMU |

## Construire
```bash
build/build-packages.sh                 # paquets et dépôt APT dans release/repo
sudo build/in-debian.sh server          # ISO, depuis Debian ou Ubuntu
```
Prévoir 15 à 30 Gio de disque. `MAVOS_GPG_KEY=<id>` signe le dépôt : ne publiez jamais un dépôt non signé.

## Tester
```bash
sudo testing/run-unit.sh
python3 testing/check-packages.py
sudo python3 testing/vm/vmtest.py live ISO --uefi
sudo python3 testing/vm/vmtest.py install ISO disque.qcow2 --uefi --encrypt --lvm
sudo python3 testing/vm/vmtest.py boot disque.qcow2 --uefi --encrypt
```

## Ajouter un module
Créez `packages/mavos-x/root/usr/lib/python3/dist-packages/mavos/x.py` avec `NAME`, `SUMMARY` et `register(parser)`. La commande `mavos` le découvre seule. Une fonction d'action renvoie des données (JSON ou `a.render`), un code entier, ou `None`. Règles : `core.run` sans shell, `core.need_root()` avant d'écrire, `core.confirm()` avant de détruire, `core.audit()` après.

## API locale v1
`http://127.0.0.1:8787/api/v1/`, lecture seule. En-tête `Authorization: Bearer <jeton>`.

| Route | Contenu |
|---|---|
| `info` | Machine, version, édition, mode |
| `monitor` | Mesures et alertes |
| `security` | Dernier audit |
| `history` | Mesures récentes et scores |
| `network`, `firewall`, `soc`, `virt`, `roles` | État de chaque module |
| `catalog` | Logiciels et état d'installation |

Codes : 401 jeton absent, 404 route inconnue, 421 en-tête Host étranger, 429 trop d'essais, 503 jeton illisible. `{"missing": true}` : pas encore collecté.

`mavos-collect` (root, chaque minute) écrit des instantanés dans `/var/lib/mavos/state` ; `mavos-console` (compte sans droits) les sert. Une faille du serveur web ne donne donc pas root.
