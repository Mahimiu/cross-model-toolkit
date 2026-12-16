#!/usr/bin/env bash
# Kopiert die Vorlagen (CLAUDE.md, AGENTS.md, .claude/settings.json) in ein Projekt-Repo.
# Bestehende Dateien werden NIE überschrieben.
#
#   ./scripts/apply-templates.sh ~/projects/HikePlanner
#
# Danach die Platzhalter <<...>> in den Dateien ausfüllen (oder Claude bitten:
# "Passe CLAUDE.md und settings.json an dieses Repo an").
set -euo pipefail

[ $# -eq 1 ] || { echo "Benutzung: $(basename "$0") <pfad-zum-repo>"; exit 1; }
TOOLKIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="$(cd "$1" && pwd)"

[ -d "$REPO/.git" ] || echo "Hinweis: $REPO ist kein Git-Repo (fahre trotzdem fort)."

copied=0
for rel in CLAUDE.md AGENTS.md .claude/settings.json; do
  src="$TOOLKIT_DIR/templates/$rel"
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
