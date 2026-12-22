# MavOS — ISO sur GitHub Release (mike-mav/mavos)

Les ISO ne peuvent pas etre committees dans le depot (limite GitHub : 100 Mo/fichier en commit, 2 Go/asset en Release).

- Minimal : 1,2 Go -> asset Release direct
- Server : 1,3 Go -> asset Release direct
- Desktop : 3,7 Go -> decoupe en 2 assets < 2 Go (`partaa`/`partab`)

## Upload (depuis ton ordinateur, ISO telechargees via tmpfiles)

```bash
sudo apt install gh
# Telecharger les volumes tmpfiles (voir LIENS-TELECHARGEMENT-20261222.txt), reassembler, verifier sha256sum -c
split -b 1900M mavos-desktop-20261222.iso mavos-desktop-20261222.iso.part
mv mavos-desktop-20261222.iso.partaa mavos-desktop-20261222.iso.partaa 2>/dev/null || true
./tools/upload-github-release.sh .
```

Release cible : https://github.com/mike-mav/mavos/releases/tag/v2026.12.22

Reassemblage Desktop cote visiteur :

```bash
cat mavos-desktop-20261222.iso.partaa mavos-desktop-20261222.iso.partab > mavos-desktop-20261222.iso
sha256sum -c mavos-desktop-20261222.iso.sha256
```
