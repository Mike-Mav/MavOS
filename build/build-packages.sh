#!/usr/bin/env bash
# Construit tous les paquets mavos-*.deb, puis un dépôt APT.
# Usage : build/build-packages.sh [dossier] ; MAVOS_GPG_KEY=<id> signe le dépôt.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$ROOT/release/repo}"
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$ROOT" log -1 --format=%ct 2>/dev/null || date +%s)}"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
rm -rf "$OUT"; mkdir -p "$OUT/pool/main" "$OUT/dists/stable/main/binary-amd64"
# script NOM RACINE LIGNE : ajoute une ligne en tête d'un script de paquet, créé au besoin
script() {
    [ -f "$2/DEBIAN/$1" ] || printf '#!/bin/sh\nset -e\n' > "$2/DEBIAN/$1"
    [ "$(sed -n 2p "$2/DEBIAN/$1")" = "set -e" ] || { echo "$2/DEBIAN/$1 : « set -e » attendu en ligne 2" >&2; exit 1; }
    printf '%s\n' "$3" | sed -i '2r /dev/stdin' "$2/DEBIAN/$1"
}
for dir in "$ROOT"/packages/*/; do
    name="$(basename "$dir")"; w="$TMP/$name"
    mkdir -p "$w"; cp -a "$dir/DEBIAN" "$w/"; [ -d "$dir/root" ] && cp -a "$dir/root/." "$w/"
    find "$w" -name __pycache__ -prune -exec rm -rf {} +
    doc="$w/usr/share/doc/$name"; mkdir -p "$doc"; cp "$ROOT/configs/copyright" "$doc/copyright"
    # Modules Python compilés à l'installation : sinon chaque appel de « mavos » les recompile
    if [ -d "$w/usr/lib/python3/dist-packages" ]; then
        script postinst "$w" "if [ \"\$1\" = configure ] && command -v py3compile >/dev/null; then py3compile -p $name || true; fi"
        script prerm "$w" "! command -v py3clean >/dev/null || py3clean -p $name || true"
    fi
    # Droits normalisés : indépendants de l'umask de la machine de construction
    find "$w" -type d -exec chmod 755 {} +
    find "$w" -type f -exec chmod 644 {} +
    for f in preinst postinst prerm postrm; do [ -f "$w/DEBIAN/$f" ] && chmod 755 "$w/DEBIAN/$f"; done
    [ -d "$w/usr/bin" ] && chmod 755 "$w"/usr/bin/*
    [ -d "$w/usr/lib/mavos" ] && find "$w/usr/lib/mavos" -type f -exec chmod 755 {} +
    [ -d "$w/usr/lib/live/config" ] && chmod 755 "$w"/usr/lib/live/config/*
    (cd "$w" && find . -type f -not -path './DEBIAN/*' -printf '%P\0' | sort -z | xargs -0 -r md5sum > DEBIAN/md5sums)
    echo "Installed-Size: $(du -sk --exclude=DEBIAN "$w" | cut -f1)" > "$TMP/size"
    sed -i "/^Architecture:/r $TMP/size" "$w/DEBIAN/control"
    find "$w" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
    dpkg-deb --root-owner-group -Zxz --build "$w" "$OUT/pool/main/" >/dev/null
done
cd "$OUT"
if command -v apt-ftparchive >/dev/null; then
    apt-ftparchive packages pool > dists/stable/main/binary-amd64/Packages
    gzip -9nk dists/stable/main/binary-amd64/Packages
    apt-ftparchive -o APT::FTPArchive::Release::Origin=MavOS -o APT::FTPArchive::Release::Label=MavOS -o APT::FTPArchive::Release::Suite=stable \
        -o APT::FTPArchive::Release::Codename=stable -o APT::FTPArchive::Release::Architectures="amd64 all" -o APT::FTPArchive::Release::Components=main \
        release dists/stable > "$TMP/Release"; mv "$TMP/Release" dists/stable/Release
    if [ -n "${MAVOS_GPG_KEY:-}" ]; then
        gpg --batch --yes -u "$MAVOS_GPG_KEY" --clearsign -o dists/stable/InRelease dists/stable/Release
        gpg --batch --yes -u "$MAVOS_GPG_KEY" -abo dists/stable/Release.gpg dists/stable/Release
        gpg --export "$MAVOS_GPG_KEY" > mavos-archive-keyring.gpg
    else
        echo "Dépôt NON signé (définissez MAVOS_GPG_KEY avant toute publication)." >&2
    fi
fi
echo "$(find pool -name '*.deb' | wc -l) paquets dans $OUT"
