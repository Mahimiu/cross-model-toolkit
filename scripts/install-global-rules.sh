#!/usr/bin/env bash
# Installiert (oder aktualisiert) die globalen Regeln für die Zusammenarbeit mit Antigravity
# in ~/.claude/CLAUDE.md. Diese Datei gilt für ALLE Projekte in Claude Code (Terminal und VS Code).
#
#   ./scripts/install-global-rules.sh            # installieren / aktualisieren
#   ./scripts/install-global-rules.sh --remove   # wieder entfernen
#
# Der Rest deiner ~/.claude/CLAUDE.md bleibt unangetastet: Das Skript verwaltet nur den Block
# zwischen den Markierungen. Vorher wird eine Sicherung angelegt.
set -euo pipefail

TOOLKIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$TOOLKIT_DIR/templates/global/CLAUDE.md"
TARGET="$HOME/.claude/CLAUDE.md"
BEGIN="<!-- BEGIN cross-model-toolkit (automatisch verwaltet, nicht von Hand ändern) -->"
END="<!-- END cross-model-toolkit -->"

mkdir -p "$(dirname "$TARGET")"
touch "$TARGET"
cp "$TARGET" "$TARGET.backup.$(date +%Y%m%d-%H%M%S)"

# alten Block entfernen (falls vorhanden)
tmp="$(mktemp)"
awk -v b="$BEGIN" -v e="$END" '
  $0 == b {skip=1; next}
  $0 == e {skip=0; next}
  !skip {lines[++n]=$0}
  END {  # Leerzeilen am Ende weglassen, damit sich beim Aktualisieren keine ansammeln
    while (n > 0 && lines[n] ~ /^[[:space:]]*$/) n--
    for (i = 1; i <= n; i++) print lines[i]
  }
' "$TARGET" > "$tmp"

if [ "${1:-}" = "--remove" ]; then
  mv "$tmp" "$TARGET"
  echo "Regeln entfernt aus $TARGET"
  exit 0
fi

{
  cat "$tmp"
  # Leerzeile als Abstand, falls die Datei schon Inhalt hat
  if [ -s "$tmp" ]; then echo; fi
  echo "$BEGIN"
  cat "$SRC"
  echo "$END"
} > "$TARGET"
rm -f "$tmp"

echo "✔ Regeln installiert in $TARGET"
echo "  Gilt ab der nächsten neuen Claude-Session (VS Code: New session, Terminal: claude neu starten)."
