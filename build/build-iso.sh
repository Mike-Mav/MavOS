#!/usr/bin/env bash
# MavOS reproducible ISO builder — Debian live-build
# Usage: ./build/build-iso.sh <minimal|desktop|server|security>
set -euo pipefail
EDITION="${1:-minimal}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(date +%s)}"
command -v lb >/dev/null || { echo "live-build missing: sudo apt install live-build debootstrap xorriso" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo (live-build needs root for chroot)." >&2; exit 1; }
case "$EDITION" in minimal|desktop|server|security) ;; *) echo "unknown edition: $EDITION" >&2; exit 1;; esac
export MAVOS_EDITION="$EDITION"
BUILD_DIR="$ROOT/build/work-$EDITION"; mkdir -p "$BUILD_DIR" "$ROOT/release"
cd "$BUILD_DIR"
rm -rf config auto
mkdir -p config/{archives,hooks/live,includes.chroot/etc/mavos,includes.chroot/usr/share/mavos,package-lists}
cp -r "$ROOT/configs/live-build/"* config/ 2>/dev/null || true
# package lists per edition (licence-separated: main = free only)
case "$EDITION" in
  minimal)  cat "$ROOT/configs/package-lists/minimal.list" > config/package-lists/mavos.list ;;
  server)   cat "$ROOT/configs/package-lists/minimal.list" "$ROOT/configs/package-lists/server.list" > config/package-lists/mavos.list ;;
  desktop)  cat "$ROOT/configs/package-lists/minimal.list" "$ROOT/configs/package-lists/desktop.list" > config/package-lists/mavos.list ;;
  security) cat "$ROOT/configs/package-lists/minimal.list" "$ROOT/configs/package-lists/desktop.list" "$ROOT/configs/package-lists/pentest-free.list" > config/package-lists/mavos.list ;;
esac
printf 'MavOS %s\n' "$EDITION" > config/includes.chroot/etc/mavos/edition
lb config \
  --distribution trixie \
  --architectures amd64 \
  --binary-images iso-hybrid \
  --iso-application "MavOS $EDITION" \
  --iso-volume "MAVOS_$EDITION" \
  --bootloaders "grub-efi,syslinux" \
  --archive-areas "main contrib non-free-firmware" \
  --security true --updates true \
  --linux-flavours amd64 \
  --initramfs live-boot \
  --memtest none \
  --debian-installer none \
  --firmware-chroot true --firmware-binary true
lb build
OUT="$ROOT/release/mavos-$EDITION-$(date -u +%Y%m%d).iso"
mv live-image-amd64.hybrid.iso "$OUT"
( cd "$ROOT/release" && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256" )
echo "Built: $OUT"; cat "$OUT.sha256"
