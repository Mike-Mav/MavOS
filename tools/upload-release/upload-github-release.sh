#!/usr/bin/env bash
# MavOS — Upload des 3 ISO en GitHub Release (mike-mav/mavos)
# A lancer depuis TON ordinateur (pas depuis le chat), apres installation de gh :
#   sudo apt install gh && gh auth login
#   ./tools/upload-github-release.sh /chemin/vers/MavOS/release
# Limites GitHub relevees : fichier committe <= 100 Mo, asset Release <= 2 Go.
# Desktop (3,7 Go) est donc decoupe en 2 assets < 2 Go a reassembler:
#   cat mavos-desktop-20261222.iso.partaa mavos-desktop-20261222.iso.partab > mavos-desktop-20261222.iso
set -euo pipefail
REL_DIR="${1:?Usage: $0 <dossier contenant les ISO>}"
TAG="v2026.12.22"
REPO="mike-mav/mavos"
command -v gh >/dev/null || { echo "Installe GitHub CLI: https://cli.github.com/  (sudo apt install gh)"; exit 1; }
cd "$REL_DIR"
for f in mavos-minimal-20261222.iso mavos-server-20261222.iso mavos-desktop-20261222.iso; do
  echo "Verification SHA256 $f"; sha256sum -c "$f.sha256"
done
gh release create "$TAG" --repo "$REPO" --title "MavOS 2026-12-22 (Minimal / Server / Desktop)" --notes "ISO Debian trixie live-build. Verifier avec sha256sum -c avant usage. Desktop >2Go: reassembler partaa+partab. Voir le depot pour le code source reproductible (build/build-iso.sh)." 2>/dev/null || echo "Release $TAG deja existante, upload des assets..."
gh release upload "$TAG" mavos-minimal-20261222.iso mavos-minimal-20261222.iso.sha256 \
  mavos-server-20261222.iso mavos-server-20261222.iso.sha256 \
  mavos-desktop-20261222.iso.partaa mavos-desktop-20261222.iso.partab mavos-desktop-20261222.iso.sha256 \
  --repo "$REPO" --clobber
echo "OK: https://github.com/$REPO/releases/tag/$TAG"
echo "Reassembler Desktop: cat mavos-desktop-20261222.iso.partaa mavos-desktop-20261222.iso.partab > mavos-desktop-20261222.iso"
