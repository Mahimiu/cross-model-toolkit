#!/usr/bin/env bash
# Startet (oder öffnet wieder) eine tmux-Session für ein Projekt.
#
#   ./scripts/start-project.sh HikePlanner        # Claude Code ohne Telegram
#   ./scripts/start-project.sh HikePlanner -t     # mit Telegram-Channel
#   ./scripts/start-project.sh HikePlanner -d     # starten, aber nicht reingehen (detached)
#   ./scripts/start-project.sh ~/Documents/ZHAW/"Semester 7"/LEIKE -t   # beliebiger Ordner (Pfad)
#   ./scripts/start-project.sh . -t               # aktueller Ordner
#   ./scripts/start-project.sh ~/Documents -t -a ~/Downloads   # zusätzlichen Ordner freigeben (mehrfach möglich)
#
# Mit -t wird eine andere laufende Telegram-Session erkannt und (nach Rückfrage) beendet,
# weil ein Bot nur mit EINER Session gleichzeitig verbunden sein kann.
#
# Layout der Session:
#   ┌──────────────────────┬────────────────┐
#   │ Claude Code          │ agy-bridge Log │
#   └──────────────────────┴────────────────┘
#
# WICHTIG zu Telegram: Ein Telegram-Bot kann nur von EINER laufenden Session abgefragt
# werden. Starte -t also nur für ein Projekt gleichzeitig (oder leg pro Projekt einen Bot an).
set -euo pipefail

usage() { echo "Benutzung: $(basename "$0") <projektname|pfad> [-t] [-d] [-n] [-a <zusatzordner>]..."; exit 1; }
[ $# -ge 1 ] || usage
NAME="$1"; shift
TELEGRAM=false; DETACH=false; NEW=false; ADD_DIRS=()
while [ $# -gt 0 ]; do
  case "$1" in
    -t|--telegram) TELEGRAM=true ;;
    -d|--detach)   DETACH=true ;;
    -n|--neu|--new) NEW=true ;;     # Claude neu starten (frischer Chat, neue Regeln)
    -a|--add-dir)
      [ $# -ge 2 ] || usage
      [ -d "$2" ] || { echo "Zusatzordner nicht gefunden: $2"; exit 1; }
      ADD_DIRS+=("$(cd "$2" && pwd -P)"); shift ;;
    *) usage ;;
  esac
  shift
done

CONFIG="$HOME/.config/cross-model/config"
# shellcheck source=/dev/null
[ -f "$CONFIG" ] && . "$CONFIG"
PROJECTS_DIR="${PROJECTS_DIR:-$HOME/projects}"
LOG="${AGY_BRIDGE_LOG:-$HOME/.agy-bridge/calls.log}"

if [[ "$NAME" == */* || "$NAME" == "." || "$NAME" == ".." ]]; then
  # Pfad zu einem beliebigen Ordner
  [ -d "$NAME" ] || { echo "Ordner nicht gefunden: $NAME"; exit 1; }
  DIR="$(cd "$NAME" && pwd -P)"
  # Session-Name aus dem Ordnernamen, nur harmlose Zeichen (Leerzeichen etc. → -)
  SESSION="$(basename "$DIR" | tr -c 'A-Za-z0-9._-' '-' | sed 's/-*$//; s/^-*//')"
  [ -n "$SESSION" ] || SESSION="projekt"
else
  # Projektname unter $PROJECTS_DIR: nur harmlose Zeichen
  if ! [[ "$NAME" =~ ^[A-Za-z0-9._-]+$ ]]; then
    echo "Ungültiger Projektname: '$NAME' (erlaubt: Buchstaben, Ziffern, . _ -). Für Ordner mit Leerzeichen den Pfad angeben."; exit 1
  fi
  DIR="$PROJECTS_DIR/$NAME"
  SESSION="$NAME"
fi

# Welche tmux-Sessions haben gerade Claude mit Telegram laufen? (auch von Hand gestartete)
telegram_sessions() {
  local s pid
  for s in $(tmux list-sessions -F '#{session_name}' 2>/dev/null); do
    for pid in $(tmux list-panes -s -t "=$s" -F '#{pane_pid}' 2>/dev/null); do
      if grep -q "channels plugin:telegram" <<<"$(ps -o command= -p "$pid" 2>/dev/null)" ||
         pgrep -P "$pid" -f 'channels plugin:telegram' >/dev/null 2>&1; then
        echo "$s"; break
      fi
    done
  done
}

attach_session() {
  if $DETACH; then
    echo "Session '$SESSION' läuft. Reingehen mit:  tmux attach -t $SESSION"
  elif [ -n "${TMUX:-}" ]; then
    tmux switch-client -t "$SESSION"     # schon in tmux → nur wechseln
  else
    tmux attach -t "$SESSION"
  fi
}

# Läuft in der Session (linker Bereich) noch Claude?
# Linker Bereich (Claude) – unabhängig von base-index/pane-base-index in der tmux.conf
left_pane() {
  tmux list-panes -t "=$SESSION:agent" -F '#{pane_left} #{pane_id}' 2>/dev/null | sort -n | awk 'NR==1{print $2}'
}
claude_running() {
  local pane pid
  pane="$(left_pane)"; [ -n "$pane" ] || return 1
  pid="$(tmux display-message -p -t "$pane" '#{pane_pid}' 2>/dev/null)"
  [ -n "$pid" ] && pgrep -P "$pid" -f 'claude' >/dev/null 2>&1
}

EXISTS=false
tmux has-session -t "=$SESSION" 2>/dev/null && EXISTS=true

if $EXISTS && ! $NEW && claude_running; then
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
  # Ein Bot = eine Session. Andere Telegram-Session(en) nach Rückfrage beenden.
  OTHERS="$(telegram_sessions | grep -vx "$SESSION" || true)"
  if [ -n "$OTHERS" ]; then
    echo "Telegram ist gerade mit dieser Session verbunden: $(echo "$OTHERS" | tr '\n' ' ')"
    echo "Ein Bot kann nur mit EINER Session gleichzeitig arbeiten."
    if [ -t 0 ]; then
      read -r -p "Diese Session(s) beenden und Telegram auf '$SESSION' umstellen? [j/N] " ok
    else
      ok="n"
    fi
    if [[ "$ok" =~ ^[jJyY]$ ]]; then
      for s in $OTHERS; do tmux kill-session -t "=$s" && echo "Beendet: $s"; done
    else
      echo "Abbruch – nichts verändert."; exit 1
    fi
  fi
  CLAUDE_CMD="claude --channels plugin:telegram@claude-plugins-official"
else
  CLAUDE_CMD="claude"
fi
for d in "${ADD_DIRS[@]}"; do CLAUDE_CMD+=" --add-dir $(printf '%q' "$d")"; done
# macOS: Mac wach halten, solange Claude mit Telegram läuft (Deckel zu = schläft trotzdem)
if $TELEGRAM && command -v caffeinate >/dev/null 2>&1; then
  CLAUDE_CMD="caffeinate -i $CLAUDE_CMD"
fi

mkdir -p "$(dirname "$LOG")"; touch "$LOG"

# Session existiert schon: nur Claude (neu) starten, Layout und Log bleiben
if $EXISTS; then
  if claude_running; then
    echo "Beende das laufende Claude in '$SESSION' (frischer Chat mit den aktuellen Regeln) …"
    tmux send-keys -t "$(left_pane)" C-c
    sleep 1; tmux send-keys -t "$(left_pane)" C-c
    for _ in 1 2 3 4 5 6 7 8 9 10; do claude_running || break; sleep 1; done
    if claude_running; then echo "Claude reagiert nicht. Beende es von Hand mit /exit und starte nochmals."; exit 1; fi
  fi
  PANE="$(left_pane)"
  if [ -z "$PANE" ]; then
    echo "Session '$SESSION' hat kein Fenster 'agent' mehr. Beenden mit: tmux kill-session -t $SESSION – dann nochmals starten."; exit 1
  fi
  tmux send-keys -t "$PANE" "cd $(printf '%q' "$DIR") && $CLAUDE_CMD" C-m
  echo "Claude in '$SESSION' neu gestartet $($TELEGRAM && echo '(mit Telegram)')"
  echo "Alten Chat fortsetzen: in Claude /resume eingeben. Rausgehen: Ctrl+B, dann D"
  attach_session; exit 0
fi

# Session aufbauen: links Claude, rechts (schmal) das Bridge-Log
tmux new-session -d -s "$SESSION" -c "$DIR" -n agent
tmux set-option -t "$SESSION" @telegram "$($TELEGRAM && echo on || echo off)"
tmux split-window -h -t "$SESSION:agent" -c "$DIR" -l 35% "tail -n 20 -F '$LOG'"
tmux select-pane -t "$SESSION:agent" -L
tmux send-keys -t "$SESSION:agent" "$CLAUDE_CMD" C-m

echo "Session '$SESSION' gestartet in $DIR $($TELEGRAM && echo '(mit Telegram)')"
for d in "${ADD_DIRS[@]}"; do echo "  + Zusatzordner: $d"; done
echo "Rausgehen ohne Beenden: Ctrl+B, dann D"
attach_session
