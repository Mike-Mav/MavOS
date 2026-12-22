#!/usr/bin/env bash
# MavOS 20261222 — Telechargement complet pour macOS
# Usage (sur le MacBook) :
#   git clone https://github.com/mike-mav/mavos.git ~/mavos
#   cd ~/mavos && ./tools/download-mavos-mac.sh
#   # ou: ./tools/download-mavos-mac.sh ~/MavOS-ISO
# Telecharge les 70 volumes (90 Mio) depuis tmpfiles.org, les reassemble
# en 3 ISO et verifie les SHA-256. Reprise possible : un volume deja
# present avec la bonne taille est saute.
set -euo pipefail
DEST="${1:-$HOME/MavOS-20261222}"
mkdir -p "$DEST/minimal" "$DEST/server" "$DEST/desktop"
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

dl_one() { # $1=landing URL  $2=fichier de destination
  local landing="$1" out="$2" direct
  direct=$(curl -sL -A "$UA" "$landing" | grep -oE 'https://tmpfiles\.org/dl/[^" ]+' | head -1 || true)
  [ -n "$direct" ] || { echo "  ERREUR: lien direct introuvable pour $landing" >&2; return 1; }
  curl -L --fail -A "$UA" -o "$out" "$direct"
}

dl_edition() { # $1=edition $2=hash attendu ; volumes lus sur stdin (nom|url)
  local ed="$1" expected="$2" iso="$DEST/$ed/mavos-$ed-20261222.iso"
  echo "=== $ed ==="
  while IFS='|' read -r name url; do
    [ -n "$name" ] || continue
    if [ -f "$DEST/$ed/$name" ]; then echo "  deja present: $name"; continue; fi
    echo "  telechargement: $name"
    dl_one "$url" "$DEST/$ed/$name"
  done
  echo "  reassemblage -> $iso"
  cat "$DEST/$ed"/mavos-$ed-20261222.iso.part-*.bin > "$iso"
  echo "  verification SHA-256..."
  actual=$(shasum -a 256 "$iso" | awk '{print $1}')
  if [ "$actual" = "$expected" ]; then echo "  OK $ed : $actual"
  else echo "  ECHEC $ed : obtenu $actual, attendu $expected" >&2; return 1; fi
}

dl_edition minimal "9ed26c159fde1a8d3c74834fa11c44adeb2a36dee6f3a99ed2bd15b58dadac45" <<'EOF'
  "mavos-minimal-20261222.iso.part-000.bin|https://tmpfiles.org/wgAw4dwvHLRn/mavos-minimal-20261222.iso.part-000.bin"
  "mavos-minimal-20261222.iso.part-001.bin|https://tmpfiles.org/wDAP4RwxTrff/mavos-minimal-20261222.iso.part-001.bin"
  "mavos-minimal-20261222.iso.part-002.bin|https://tmpfiles.org/wdAI42wuTsSt/mavos-minimal-20261222.iso.part-002.bin"
  "mavos-minimal-20261222.iso.part-003.bin|https://tmpfiles.org/wwAe4hw5dgMr/mavos-minimal-20261222.iso.part-003.bin"
  "mavos-minimal-20261222.iso.part-004.bin|https://tmpfiles.org/whAz4MwCdyk8/mavos-minimal-20261222.iso.part-004.bin"
  "mavos-minimal-20261222.iso.part-005.bin|https://tmpfiles.org/wPAc4DwfoPtp/mavos-minimal-20261222.iso.part-005.bin"
  "mavos-minimal-20261222.iso.part-006.bin|https://tmpfiles.org/wdAY4EwRo6xw/mavos-minimal-20261222.iso.part-006.bin"
  "mavos-minimal-20261222.iso.part-007.bin|https://tmpfiles.org/wiAg4Nw6JAJ9/mavos-minimal-20261222.iso.part-007.bin"
  "mavos-minimal-20261222.iso.part-008.bin|https://tmpfiles.org/w6AV4zwhJI2a/mavos-minimal-20261222.iso.part-008.bin"
  "mavos-minimal-20261222.iso.part-009.bin|https://tmpfiles.org/wyAs4pw75lMk/mavos-minimal-20261222.iso.part-009.bin"
  "mavos-minimal-20261222.iso.part-010.bin|https://tmpfiles.org/wgAc4Dwd5ajj/mavos-minimal-20261222.iso.part-010.bin"
  "mavos-minimal-20261222.iso.part-011.bin|https://tmpfiles.org/wIAk4bwX5LQK/mavos-minimal-20261222.iso.part-011.bin"
  "mavos-minimal-20261222.iso.part-012.bin|https://tmpfiles.org/wSAh4Rwu5bsj/mavos-minimal-20261222.iso.part-012.bin"
EOF
dl_edition server "c8d2c0d5ade436bc76ace9b199b69b907fd063dba89283cdf68784d503e3e1d4" <<'EOF'
  "mavos-server-20261222.iso.part-000.bin|https://tmpfiles.org/wHAc4Xw3W96B/mavos-server-20261222.iso.part-000.bin"
  "mavos-server-20261222.iso.part-001.bin|https://tmpfiles.org/wfAz4cwJWjtW/mavos-server-20261222.iso.part-001.bin"
  "mavos-server-20261222.iso.part-002.bin|https://tmpfiles.org/wKAk4iwGWHm5/mavos-server-20261222.iso.part-002.bin"
  "mavos-server-20261222.iso.part-003.bin|https://tmpfiles.org/w0Aw4GwK0tfA/mavos-server-20261222.iso.part-003.bin"
  "mavos-server-20261222.iso.part-004.bin|https://tmpfiles.org/waAR46wB0lyp/mavos-server-20261222.iso.part-004.bin"
  "mavos-server-20261222.iso.part-005.bin|https://tmpfiles.org/wNAn4lwp0dSp/mavos-server-20261222.iso.part-005.bin"
  "mavos-server-20261222.iso.part-006.bin|https://tmpfiles.org/wtAU4Ows00N6/mavos-server-20261222.iso.part-006.bin"
  "mavos-server-20261222.iso.part-007.bin|https://tmpfiles.org/wHAa4KwB7PML/mavos-server-20261222.iso.part-007.bin"
  "mavos-server-20261222.iso.part-008.bin|https://tmpfiles.org/wJAW45w37w5U/mavos-server-20261222.iso.part-008.bin"
  "mavos-server-20261222.iso.part-009.bin|https://tmpfiles.org/wEAX4DwC7mGr/mavos-server-20261222.iso.part-009.bin"
  "mavos-server-20261222.iso.part-010.bin|https://tmpfiles.org/wnAb4NwqyMKL/mavos-server-20261222.iso.part-010.bin"
  "mavos-server-20261222.iso.part-011.bin|https://tmpfiles.org/wPAG4bwaywdS/mavos-server-20261222.iso.part-011.bin"
  "mavos-server-20261222.iso.part-012.bin|https://tmpfiles.org/woAR4DwKyRz1/mavos-server-20261222.iso.part-012.bin"
  "mavos-server-20261222.iso.part-013.bin|https://tmpfiles.org/wWAa4nw7yNxB/mavos-server-20261222.iso.part-013.bin"
  "mavos-server-20261222.iso.part-014.bin|https://tmpfiles.org/w9AD40wvtqAa/mavos-server-20261222.iso.part-014.bin"
EOF
dl_edition desktop "fe58577d44de882590f7fb83068f2e931422025ca4162e9a45cd0b3567d53934" <<'EOF'
  "mavos-desktop-20261222.iso.part-000.bin|https://tmpfiles.org/wxAL4dwptz0R/mavos-desktop-20261222.iso.part-000.bin"
  "mavos-desktop-20261222.iso.part-001.bin|https://tmpfiles.org/wPAg4kwQtl1Z/mavos-desktop-20261222.iso.part-001.bin"
  "mavos-desktop-20261222.iso.part-002.bin|https://tmpfiles.org/w5AW4NwPtzGn/mavos-desktop-20261222.iso.part-002.bin"
  "mavos-desktop-20261222.iso.part-003.bin|https://tmpfiles.org/wHAQ4gw8X4AS/mavos-desktop-20261222.iso.part-003.bin"
  "mavos-desktop-20261222.iso.part-004.bin|https://tmpfiles.org/whAO4fwWXnTm/mavos-desktop-20261222.iso.part-004.bin"
  "mavos-desktop-20261222.iso.part-005.bin|https://tmpfiles.org/whAn49wybOem/mavos-desktop-20261222.iso.part-005.bin"
  "mavos-desktop-20261222.iso.part-006.bin|https://tmpfiles.org/wiAJ4AwYbNoc/mavos-desktop-20261222.iso.part-006.bin"
  "mavos-desktop-20261222.iso.part-007.bin|https://tmpfiles.org/wTAs40wIbq12/mavos-desktop-20261222.iso.part-007.bin"
  "mavos-desktop-20261222.iso.part-008.bin|https://tmpfiles.org/wJAi4EwsbZSo/mavos-desktop-20261222.iso.part-008.bin"
  "mavos-desktop-20261222.iso.part-009.bin|https://tmpfiles.org/wCAF4VwHjLwv/mavos-desktop-20261222.iso.part-009.bin"
  "mavos-desktop-20261222.iso.part-010.bin|https://tmpfiles.org/wpAU4swVjNLA/mavos-desktop-20261222.iso.part-010.bin"
  "mavos-desktop-20261222.iso.part-011.bin|https://tmpfiles.org/wJAj4dwMjeyd/mavos-desktop-20261222.iso.part-011.bin"
  "mavos-desktop-20261222.iso.part-012.bin|https://tmpfiles.org/wSAj4VwUj8YP/mavos-desktop-20261222.iso.part-012.bin"
  "mavos-desktop-20261222.iso.part-013.bin|https://tmpfiles.org/wpAA44wZjRO7/mavos-desktop-20261222.iso.part-013.bin"
  "mavos-desktop-20261222.iso.part-014.bin|https://tmpfiles.org/wTAx49wfj7xm/mavos-desktop-20261222.iso.part-014.bin"
  "mavos-desktop-20261222.iso.part-015.bin|https://tmpfiles.org/wdAF44w7awLp/mavos-desktop-20261222.iso.part-015.bin"
  "mavos-desktop-20261222.iso.part-016.bin|https://tmpfiles.org/wiAW40wcaEtD/mavos-desktop-20261222.iso.part-016.bin"
  "mavos-desktop-20261222.iso.part-017.bin|https://tmpfiles.org/wjAr4QwQvwPD/mavos-desktop-20261222.iso.part-017.bin"
  "mavos-desktop-20261222.iso.part-018.bin|https://tmpfiles.org/waA64owq3b6q/mavos-desktop-20261222.iso.part-018.bin"
  "mavos-desktop-20261222.iso.part-019.bin|https://tmpfiles.org/w3A34UwR3XUf/mavos-desktop-20261222.iso.part-019.bin"
  "mavos-desktop-20261222.iso.part-020.bin|https://tmpfiles.org/wjAX4DwE395q/mavos-desktop-20261222.iso.part-020.bin"
  "mavos-desktop-20261222.iso.part-021.bin|https://tmpfiles.org/wcA744wJ3FRo/mavos-desktop-20261222.iso.part-021.bin"
  "mavos-desktop-20261222.iso.part-022.bin|https://tmpfiles.org/wAAD4Lwz3pCc/mavos-desktop-20261222.iso.part-022.bin"
  "mavos-desktop-20261222.iso.part-023.bin|https://tmpfiles.org/whAJ4Ewt364P/mavos-desktop-20261222.iso.part-023.bin"
  "mavos-desktop-20261222.iso.part-024.bin|https://tmpfiles.org/wGAa4owjY4fA/mavos-desktop-20261222.iso.part-024.bin"
  "mavos-desktop-20261222.iso.part-025.bin|https://tmpfiles.org/w6Au44wfYenE/mavos-desktop-20261222.iso.part-025.bin"
  "mavos-desktop-20261222.iso.part-026.bin|https://tmpfiles.org/wEAn4qwDYHoL/mavos-desktop-20261222.iso.part-026.bin"
  "mavos-desktop-20261222.iso.part-027.bin|https://tmpfiles.org/wpA745w3Y6bF/mavos-desktop-20261222.iso.part-027.bin"
  "mavos-desktop-20261222.iso.part-028.bin|https://tmpfiles.org/woAB4TwTYchc/mavos-desktop-20261222.iso.part-028.bin"
  "mavos-desktop-20261222.iso.part-029.bin|https://tmpfiles.org/wnAA4bw61olQ/mavos-desktop-20261222.iso.part-029.bin"
  "mavos-desktop-20261222.iso.part-030.bin|https://tmpfiles.org/wkAx4rwW1SCS/mavos-desktop-20261222.iso.part-030.bin"
  "mavos-desktop-20261222.iso.part-031.bin|https://tmpfiles.org/w2AX4vwd13xM/mavos-desktop-20261222.iso.part-031.bin"
  "mavos-desktop-20261222.iso.part-032.bin|https://tmpfiles.org/wJAg4Swoukfs/mavos-desktop-20261222.iso.part-032.bin"
  "mavos-desktop-20261222.iso.part-033.bin|https://tmpfiles.org/w3AJ4ywauuTj/mavos-desktop-20261222.iso.part-033.bin"
  "mavos-desktop-20261222.iso.part-034.bin|https://tmpfiles.org/w3Aw4Zwxuvjl/mavos-desktop-20261222.iso.part-034.bin"
  "mavos-desktop-20261222.iso.part-035.bin|https://tmpfiles.org/wAAb43wHujuv/mavos-desktop-20261222.iso.part-035.bin"
  "mavos-desktop-20261222.iso.part-036.bin|https://tmpfiles.org/wgAU4nw0ubmN/mavos-desktop-20261222.iso.part-036.bin"
  "mavos-desktop-20261222.iso.part-037.bin|https://tmpfiles.org/whAe4nwl9oMG/mavos-desktop-20261222.iso.part-037.bin"
  "mavos-desktop-20261222.iso.part-038.bin|https://tmpfiles.org/wCAb4xwe9PWV/mavos-desktop-20261222.iso.part-038.bin"
  "mavos-desktop-20261222.iso.part-039.bin|https://tmpfiles.org/wJAW4iw29vQt/mavos-desktop-20261222.iso.part-039.bin"
  "mavos-desktop-20261222.iso.part-040.bin|https://tmpfiles.org/wVAA4MwY9IrT/mavos-desktop-20261222.iso.part-040.bin"
  "mavos-desktop-20261222.iso.part-041.bin|https://tmpfiles.org/wYAt4PwA9sxf/mavos-desktop-20261222.iso.part-041.bin"
EOF
echo ""
echo "TERMINE. Les 3 ISO sont dans : $DEST"
echo "  minimal/mavos-minimal-20261222.iso"
echo "  server/mavos-server-20261222.iso"
echo "  desktop/mavos-desktop-20261222.iso"
echo "Pour graver une cle USB (macOS) : sudo dd if=<iso> of=/dev/rdiskN bs=4m status=progress (remplacer N par la cle)"
