#!/usr/bin/env bash
# Kopiert die Vorlagen in einen Ordner. Bestehende Dateien werden NIE überschrieben.
#
#   ./scripts/apply-templates.sh ~/projects/HikePlanner              # Code-Projekt
#   ./scripts/apply-templates.sh --study "~/Documents/ZHAW/Semester 7/LEIKE"   # Studienordner
#
# Danach die Platzhalter <<...>> in den Dateien ausfüllen (oder Claude bitten:
# "Passe CLAUDE.md und settings.json an dieses Repo an").
set -euo pipefail

STUDY=false
if [ "${1:-}" = "--study" ]; then STUDY=true; shift; fi
[ $# -eq 1 ] || { echo "Benutzung: $(basename "$0") [--study] <pfad-zum-ordner>"; exit 1; }
TOOLKIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="$(cd "$1" && pwd)"

if $STUDY; then
  FILES=(CLAUDE.md); SRC_DIR="$TOOLKIT_DIR/templates/study"
  mkdir -p "$REPO/texte"
else
  FILES=(CLAUDE.md AGENTS.md .claude/settings.json); SRC_DIR="$TOOLKIT_DIR/templates"
  [ -d "$REPO/.git" ] || echo "Hinweis: $REPO ist kein Git-Repo (fahre trotzdem fort)."
fi

copied=0
for rel in "${FILES[@]}"; do
  src="$SRC_DIR/$rel"
  dst="$REPO/$rel"
  if [ -e "$dst" ]; then
    echo "  übersprungen (existiert schon): $rel"
  else
    mkdir -p "$(dirname "$dst")"
    cp "$src" "$dst"
    echo "  kopiert: $rel"
    copied=$((copied + 1))
  fi
done

echo
if ((copied)); then
  echo "Fertig. Jetzt die Platzhalter <<...>> ausfüllen:"
  grep -rn '<<' "$REPO/CLAUDE.md" "$REPO/AGENTS.md" 2>/dev/null | sed 's/^/  /' || true
else
  echo "Nichts kopiert – alle Dateien gab es schon."
fi
