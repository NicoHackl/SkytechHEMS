#!/usr/bin/env bash
# Oberfläche bauen (mit Typprüfung) und mit dem eingecheckten Bundle in app/static/ vergleichen (D-035).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
neu="$(mktemp -d)"
trap 'rm -rf "$neu"' EXIT
npm --prefix web ci --no-audit --no-fund
npm --prefix web run build -- --outDir "$neu"
if ! diff -rq "$neu" app/static; then
    echo "app/static weicht vom frischen Build ab: 'cd web && npm run build' ausführen und das Ergebnis mitcommitten." >&2
    exit 1
fi
