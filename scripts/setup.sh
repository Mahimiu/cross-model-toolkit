#!/usr/bin/env bash
# cross-model-toolkit – einmalige Einrichtung auf macOS (Homebrew), einem Ubuntu/Debian-Server oder in WSL.
#
#   ./scripts/setup.sh                 # Projekte liegen in ~/projects
#   PROJECTS_DIR=~/code ./scripts/setup.sh
#
# Was das Skript macht (und nur das):
#   1. installiert tmux und git per brew (macOS) bzw. apt (Linux), falls sie fehlen
#   2. verlinkt tmux/tmux.conf nach ~/.tmux.conf (alte Datei wird gesichert)
#   3. schreibt ~/.config/cross-model/config (Pfad zu Projekten und Toolkit)
#   4. registriert die agy-bridge in Claude Code (falls claude, uv und agy vorhanden sind)
#   5. prüft, was noch fehlt, und sagt dir, wie du es installierst
#
# Es lädt NICHTS aus dem Internet herunter und führt keine fremden Skripte aus.
set -euo pipefail

TOOLKIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECTS_DIR="${PROJECTS_DIR:-$HOME/projects}"
CONFIG_DIR="$HOME/.config/cross-model"

ok()   { printf '  \033[32m✔\033[0m %s\n' "$*"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$*"; }
step() { printf '\n\033[1m%s\033[0m\n' "$*"; }

missing=()

# --------------------------------------------------------------------- 1. Pakete
step "1/5  Pakete (tmux, git)"
need_apt=()
for pkg in tmux git; do
  if command -v "$pkg" >/dev/null 2>&1; then ok "$pkg vorhanden"; else need_apt+=("$pkg"); fi
done
if ((${#need_apt[@]})); then
  if command -v brew >/dev/null 2>&1; then          # macOS (Homebrew)
    echo "  installiere mit Homebrew: ${need_apt[*]}"
    brew install "${need_apt[@]}"
    ok "installiert: ${need_apt[*]}"
  elif command -v apt-get >/dev/null 2>&1; then     # Ubuntu/Debian/WSL
    echo "  installiere: ${need_apt[*]} (sudo nötig)"
    sudo apt-get update -qq && sudo apt-get install -y -qq "${need_apt[@]}"
    ok "installiert: ${need_apt[*]}"
  else
    warn "weder brew noch apt gefunden – bitte selbst installieren: ${need_apt[*]}"
    missing+=("${need_apt[@]}")
  fi
fi

# --------------------------------------------------------------------- 2. tmux.conf
step "2/5  tmux-Konfiguration"
target="$HOME/.tmux.conf"
source_conf="$TOOLKIT_DIR/tmux/tmux.conf"
if [ -L "$target" ] && [ "$(readlink "$target")" = "$source_conf" ]; then
  ok "$target ist schon verlinkt"
else
  if [ -e "$target" ] || [ -L "$target" ]; then
    backup="$target.backup.$(date +%Y%m%d-%H%M%S)"
    mv "$target" "$backup"
    warn "alte ~/.tmux.conf gesichert nach $backup"
  fi
  ln -s "$source_conf" "$target"
  ok "$target → $source_conf"
fi

# --------------------------------------------------------------------- 3. Config
step "3/5  Konfiguration"
mkdir -p "$CONFIG_DIR" "$PROJECTS_DIR"
cat > "$CONFIG_DIR/config" <<EOF
# von setup.sh erzeugt – darf von Hand angepasst werden
TOOLKIT_DIR="$TOOLKIT_DIR"
PROJECTS_DIR="$PROJECTS_DIR"
EOF
ok "$CONFIG_DIR/config geschrieben (PROJECTS_DIR=$PROJECTS_DIR)"

# --------------------------------------------------------------------- 4. Bridge
step "4/5  agy-bridge in Claude Code registrieren"
have_all=true
for tool in claude uv agy; do
  if command -v "$tool" >/dev/null 2>&1; then ok "$tool vorhanden"; else warn "$tool fehlt"; missing+=("$tool"); have_all=false; fi
done
if $have_all; then
  if claude mcp get agy-bridge >/dev/null 2>&1; then
    ok "agy-bridge ist schon registriert (zum Neu-Registrieren: claude mcp remove agy-bridge -s user)"
  else
    claude mcp add agy-bridge -s user \
      -e AGY_BRIDGE_ALLOWED_ROOTS="$PROJECTS_DIR" \
      -- uv run --script "$TOOLKIT_DIR/bridge/agy_bridge.py"
    ok "agy-bridge registriert, freigegeben für $PROJECTS_DIR"
  fi
else
  warn "übersprungen – erst die fehlenden Tools installieren, dann setup.sh nochmal starten"
fi

# --------------------------------------------------------------------- 5. Zusammenfassung
step "5/5  Zusammenfassung"
if ((${#missing[@]} == 0)); then
  ok "Alles bereit. Nächster Schritt:  $TOOLKIT_DIR/scripts/start-project.sh <projektname>"
else
  warn "Es fehlt noch: ${missing[*]}"
  echo
  echo "  So installierst du es (jeweils offizielle Quelle, bitte vorher ansehen):"
  for m in "${missing[@]}"; do
    case "$m" in
      claude) echo "   • Claude Code:  https://code.claude.com/docs  (Abschnitt Setup)";;
      uv)     echo "   • uv:           macOS: brew install uv  ·  sonst: https://docs.astral.sh/uv/getting-started/installation/";;
      agy)    echo "   • Antigravity CLI:  https://antigravity.google/docs/cli/install  → danach einmal 'agy' starten und einloggen";;
      *)      echo "   • $m:  per Paketmanager installieren";;
    esac
  done
  echo
  echo "  Danach dieses Skript einfach nochmal ausführen – es ist wiederholbar."
fi
