#!/usr/bin/env bash
# Startet die "Hub"-Session: Claude + Telegram im Dokumente-Ordner, ~/Downloads zusätzlich freigegeben.
# agy wird über die Bridge automatisch genutzt (nichts extra starten).
#
#   ./scripts/start-hub.sh        # starten (oder wieder öffnen)
#   ./scripts/start-hub.sh -n     # Claude neu starten (frischer Chat, aktuelle Regeln)
#   ./scripts/start-hub.sh -d     # starten, aber nicht reingehen
#
# Anpassen in ~/.config/cross-model/config:
#   HUB_DIR="$HOME/Documents"
#   HUB_EXTRA_DIRS="$HOME/Downloads"        # mehrere mit ":" trennen
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd -P)"
CONFIG="$HOME/.config/cross-model/config"
# shellcheck source=/dev/null
[ -f "$CONFIG" ] && . "$CONFIG"
HUB_DIR="${HUB_DIR:-$HOME/Documents}"
HUB_EXTRA_DIRS="${HUB_EXTRA_DIRS:-$HOME/Downloads}"

[ -d "$HUB_DIR" ] || { echo "Hub-Ordner nicht gefunden: $HUB_DIR"; exit 1; }

# Übersichts-CLAUDE.md anlegen, falls noch keine da ist (nie überschreiben)
if [ ! -e "$HUB_DIR/CLAUDE.md" ]; then
  cp "$HERE/../templates/hub/CLAUDE.md" "$HUB_DIR/CLAUDE.md"
  echo "Angelegt: $HUB_DIR/CLAUDE.md (Regeln für die Hub-Session – gern anpassen)"
fi

ARGS=("$HUB_DIR" -t)
IFS=':' read -r -a extra <<<"$HUB_EXTRA_DIRS"
for d in "${extra[@]}"; do [ -n "$d" ] && [ -d "$d" ] && ARGS+=(-a "$d"); done
exec "$HERE/start-project.sh" "${ARGS[@]}" "$@"
