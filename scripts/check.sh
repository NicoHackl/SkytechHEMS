#!/usr/bin/env bash
# Einzige Befehlsquelle: Tabelle „Befehle“ in AGENTS.md. Lokal und in Skytech X: Installation, Linting, Tests.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
for purpose in 'Abhängigkeiten installieren' 'Linting / Formatierung' 'Tests'; do
    command_text="$(awk -v purpose="$purpose" 'index($0, "| " purpose " | `") == 1 { sub(/^[^`]*`/, ""); sub(/`[[:space:]]*\|[[:space:]]*$/, ""); print }' AGENTS.md)"
    if [ -z "$command_text" ] || [[ "$command_text" == *'{{'* ]]; then
        echo "Prüfbefehl für $purpose in AGENTS.md fehlt oder ist noch nicht eingerichtet." >&2
        exit 1
    fi
    printf '\n▶ %s\n' "$purpose"
    bash -e -o pipefail -c "$command_text"
done
