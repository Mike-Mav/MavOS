#!/usr/bin/env bash
# Prépare un Debian 13 isolé (chroot) et y construit une ISO, depuis n'importe
# quelle distribution disposant de debootstrap. Usage : sudo build/in-debian.sh <édition>
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; C="${MAVOS_CHROOT:-/var/tmp/mavos-builder}"
MIRROR="${MAVOS_MIRROR:-http://deb.debian.org/debian/}"
KEYS=/usr/share/keyrings/debian-archive-keyring.gpg
[ -f "$KEYS" ] || { echo "apt install debian-archive-keyring" >&2; exit 1; }
if [ ! -x "$C/usr/bin/lb" ]; then
    if [ ! -e "$C/.bootstrapped" ]; then
        rm -rf --one-file-system "$C"
        debootstrap --variant=minbase --keyring="$KEYS" --include=ca-certificates trixie "$C" "$MIRROR"
        touch "$C/.bootstrapped"
    fi
    if [ -n "${MAVOS_CA:-}" ]; then cp "$MAVOS_CA" "$C/usr/local/share/ca-certificates/build.crt"; chroot "$C" update-ca-certificates; fi
    chroot "$C" apt-get update
    chroot "$C" apt-get install -y --no-install-recommends live-build debootstrap debian-archive-keyring xorriso squashfs-tools grub-pc-bin \
        grub-efi-amd64-bin mtools dosfstools apt-utils gpg git rsync cpio python3 librsvg2-bin
fi
cleanup() { for m in src/mavos dev/pts dev proc sys; do umount -l "$C/$m" 2>/dev/null || true; done; }
trap cleanup EXIT
mkdir -p "$C/src/mavos"
mount --bind "$ROOT" "$C/src/mavos"; mount -t proc proc "$C/proc"; mount -t sysfs sys "$C/sys"; mount --bind /dev "$C/dev"; mount --bind /dev/pts "$C/dev/pts"
cp /etc/resolv.conf "$C/etc/resolv.conf"; cp /etc/hosts "$C/etc/hosts"
chroot "$C" /usr/bin/env MAVOS_WORK=/var/tmp MAVOS_MIRROR="$MIRROR" SOURCE_DATE_EPOCH="$(git -C "$ROOT" log -1 --format=%ct)" /src/mavos/build/build-iso.sh "$@"
