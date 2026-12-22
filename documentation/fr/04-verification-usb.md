# Vérification des images & clé USB bootable
## Vérifier SHA-256
```bash
sha256sum -c mavos-desktop-AAAAMMJJ.iso.sha256
# Linux/macOS. Windows : Get-FileHash mavos-*.iso -Algorithm SHA256
```
Ne démarrez jamais une image dont le hash ne correspond pas.
## Créer la clé USB (Linux — DESTRUCTIF pour la clé)
```bash
lsblk   # identifiez VOTRE clé, ex. /dev/sdX — vérifiez deux fois
sudo dd if=mavos-desktop-AAAAMMJJ.iso of=/dev/sdX bs=4M status=progress oflag=sync
```
Vérifiez ensuite la clé : `sudo sha256sum /dev/sdX` doit rendre le même hash que le `.sha256` (adapter au cas d'erreur éventuel du lecteur).
Alternative graphique : Ventoy / balenaEtcher / Rufus (mode DD pour Ubuntu/Debian hybrides).
