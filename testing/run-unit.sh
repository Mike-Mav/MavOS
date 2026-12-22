#!/usr/bin/env bash
# Assemble les modules de tous les paquets puis lance les tests.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
for d in "$ROOT"/packages/*/root/usr/lib/python3/dist-packages; do cp -r "$d/." "$TMP/"; done
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TMP" python3 -W error::SyntaxWarning -m unittest discover -s "$ROOT/testing/unit" "$@"
