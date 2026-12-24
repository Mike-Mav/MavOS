#!/usr/bin/env bash
# Construit une ISO MavOS avec Debian live-build.
# Usage : sudo build/build-iso.sh <minimal|server|desktop|security|recovery>
# À lancer sur Debian 13 ; ailleurs, passer par build/in-debian.sh.
set -euo pipefail
ED="${1:?édition : minimal, server, desktop, security ou recovery}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LIST="$ROOT/configs/editions"; [ -f "$LIST/$ED.list" ] && [ "$ED" != common ] || { echo "édition inconnue : $ED" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || { echo "root requis" >&2; exit 1; }
command -v lb >/dev/null || { echo "apt install live-build" >&2; exit 1; }
MIRROR="${MAVOS_MIRROR:-http://deb.debian.org/debian/}"; SECURITY="${MAVOS_SECURITY_MIRROR:-http://security.debian.org/debian-security/}"
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$ROOT" log -1 --format=%ct 2>/dev/null || date +%s)}"
VERSION="1.0"; W="${MAVOS_WORK:-$ROOT/build}/work-$ED"
mkdir -p "$W" "$ROOT/release"; cd "$W"
lb clean --all >/dev/null 2>&1 || true; rm -rf config
OPTS=(); [ -n "${http_proxy:-}" ] && OPTS+=(--apt-http-proxy "$http_proxy")
[ -n "${MAVOS_APT_OPTIONS:-}" ] && OPTS+=(--apt-options "--yes $MAVOS_APT_OPTIONS")
# zstd : relu bien plus vite que xz, le défaut de live-build. En session live, chaque programme ouvert en dépend.
OPTS+=(--chroot-squashfs-compression-type "${MAVOS_COMPRESSION:-zstd}")
lb config --mode debian --distribution trixie --architectures amd64 --archive-areas "main contrib non-free-firmware" \
    --mirror-bootstrap "$MIRROR" --mirror-chroot "$MIRROR" --mirror-chroot-security "$SECURITY" \
    --mirror-binary http://deb.debian.org/debian/ --mirror-binary-security http://security.debian.org/debian-security/ \
    --security true --updates true --apt-indices false --apt-recommends true --linux-flavours amd64 \
    --binary-images iso-hybrid --bootloaders "grub-pc,grub-efi" --uefi-secure-boot enable \
    --debian-installer none --memtest none --firmware-chroot false --firmware-binary false \
    --bootappend-live "boot=live components quiet splash hostname=mavos username=mavos user-fullname=MavOS locales=fr_FR.UTF-8 keyboard-layouts=fr timezone=Europe/Paris" \
    --iso-application "MavOS $VERSION $ED" --iso-publisher "MavOS Project" --iso-volume "MAVOS_${ED^^}" --image-name "mavos-$ED" --checksums sha256 "${OPTS[@]}"
expand() { while IFS= read -r l; do case "$l" in "#include "*) expand "$LIST/${l#\#include }" ;; *) echo "$l" ;; esac; done < "$1"; }
{ expand "$LIST/common.list"; expand "$LIST/$ED.list"; } | grep -v '^#' > config/package-lists/mavos.list.chroot
"$ROOT/build/build-packages.sh" "$W/repo"
mkdir -p config/packages.chroot
for p in $(python3 "$ROOT/build/closure.py" config/package-lists/mavos.list.chroot); do cp repo/pool/main/"$p"_*.deb config/packages.chroot/; done
mkdir -p config/includes.chroot_after_packages/etc/mavos; echo "$ED" > config/includes.chroot_after_packages/etc/mavos/edition
cp "$ROOT"/configs/hooks/*.hook.chroot config/hooks/normal/; chmod +x config/hooks/normal/*
# live-build efface les modules Python compilés : chaque outil les recompilerait à chaque lancement
rm -f config/hooks/normal/*-remove-python-pyc.hook.chroot
# Menus de démarrage
mkdir -p config/bootloaders; cp -r /usr/share/live/build/bootloaders/grub-pc config/bootloaders/
cp "$ROOT/configs/grub/"* config/bootloaders/grub-pc/; cp "$ROOT/branding/splash/grub.png" config/bootloaders/grub-pc/splash.png
rm -f config/bootloaders/grub-pc/splash.svg*
sed -i "s/^title-text:.*/title-text: \"MavOS $VERSION\"/; s/^        selected_item_color=.*/        selected_item_color= \"#00d4ff\"/" config/bootloaders/grub-pc/live-theme/theme.txt
lb build
ISO="$(ls -1 mavos-"$ED"*.iso | head -1)"; OUT="$ROOT/release/mavos-$VERSION-$ED-amd64.iso"
mv "$ISO" "$OUT"; cp chroot.packages.live "$ROOT/release/mavos-$VERSION-$ED-amd64.packages" 2>/dev/null || true
(cd "$ROOT/release" && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256")
ls -lh "$OUT"; cat "$OUT.sha256"
