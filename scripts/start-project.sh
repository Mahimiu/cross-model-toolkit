#!/usr/bin/env bash
# Startet (oder öffnet wieder) eine tmux-Session für ein Projekt.
#
#   ./scripts/start-project.sh HikePlanner        # Claude Code ohne Telegram
#   ./scripts/start-project.sh HikePlanner -t     # mit Telegram-Channel
#   ./scripts/start-project.sh HikePlanner -d     # starten, aber nicht reingehen (detached)
#
# Layout der Session:
#   ┌──────────────────────┬────────────────┐
#   │ Claude Code          │ agy-bridge Log │
#   └──────────────────────┴────────────────┘
#
# WICHTIG zu Telegram: Ein Telegram-Bot kann nur von EINER laufenden Session abgefragt
# werden. Starte -t also nur für ein Projekt gleichzeitig (oder leg pro Projekt einen Bot an).
set -euo pipefail

usage() { echo "Benutzung: $(basename "$0") <projektname> [-t] [-d]"; exit 1; }
[ $# -ge 1 ] || usage
NAME="$1"; shift
TELEGRAM=false; DETACH=false
for arg in "$@"; do
  case "$arg" in
    -t|--telegram) TELEGRAM=true ;;
    -d|--detach)   DETACH=true ;;
    *) usage ;;
  esac
done

# Projektname: nur harmlose Zeichen (wird Session-Name und Ordnername)
if ! [[ "$NAME" =~ ^[A-Za-z0-9._-]+$ ]]; then
  echo "Ungültiger Projektname: '$NAME' (erlaubt: Buchstaben, Ziffern, . _ -)"; exit 1
fi

CONFIG="$HOME/.config/cross-model/config"
# shellcheck source=/dev/null
[ -f "$CONFIG" ] && . "$CONFIG"
PROJECTS_DIR="${PROJECTS_DIR:-$HOME/projects}"
DIR="$PROJECTS_DIR/$NAME"
LOG="${AGY_BRIDGE_LOG:-$HOME/.agy-bridge/calls.log}"
SESSION="$NAME"

attach_session() {
  if $DETACH; then
    echo "Session '$SESSION' läuft. Reingehen mit:  tmux attach -t $SESSION"
  elif [ -n "${TMUX:-}" ]; then
    tmux switch-client -t "$SESSION"     # schon in tmux → nur wechseln
  else
    tmux attach -t "$SESSION"
  fi
}

# Läuft die Session schon? Dann nur wieder rein.
if tmux has-session -t "=$SESSION" 2>/dev/null; then
  echo "Session '$SESSION' läuft bereits – verbinde."
  attach_session; exit 0
fi

if [ ! -d "$DIR" ]; then
  echo "Projektordner nicht gefunden: $DIR"
  echo "Tipp: git clone https://github.com/<user>/$NAME.git \"$DIR\""
  exit 1
fi
command -v claude >/dev/null 2>&1 || { echo "claude nicht gefunden – erst scripts/setup.sh ausführen."; exit 1; }

if $TELEGRAM; then
  # Warnen, wenn schon eine andere Session Telegram nutzt
  if grep -q ' on$' <<<"$(tmux list-sessions -F '#{session_name} #{@telegram}' 2>/dev/null)"; then
    echo "Achtung: Eine andere Session nutzt schon Telegram:"
    tmux list-sessions -F '  #{session_name} #{@telegram}' | grep ' on$'
    echo "Ein Bot kann nur von einer Session gleichzeitig abgefragt werden. Abbruch."
    exit 1
  fi
  CLAUDE_CMD="claude --channels plugin:telegram@claude-plugins-official"
else
  CLAUDE_CMD="claude"
fi

mkdir -p "$(dirname "$LOG")"; touch "$LOG"

# Session aufbauen: links Claude, rechts (schmal) das Bridge-Log
tmux new-session -d -s "$SESSION" -c "$DIR" -n agent
tmux set-option -t "$SESSION" @telegram "$($TELEGRAM && echo on || echo off)"
tmux split-window -h -t "$SESSION:agent" -c "$DIR" -l 35% "tail -n 20 -F '$LOG'"
tmux select-pane -t "$SESSION:agent" -L
tmux send-keys -t "$SESSION:agent" "$CLAUDE_CMD" C-m

echo "Session '$SESSION' gestartet in $DIR $($TELEGRAM && echo '(mit Telegram)')"
echo "Rausgehen ohne Beenden: Ctrl+B, dann D"
attach_session
