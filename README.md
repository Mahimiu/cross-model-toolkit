# cross-model-toolkit

Mein Setup, damit **Claude Code** selbständig an Projekten arbeitet, **Antigravity** als zweites Modell den Code reviewt und ich alles per **Telegram** steuere. Das Ganze läuft 24/7 in **tmux** auf einem Server.

```
Telegram (ich)
   │  Aufträge & Entscheidungen
   ▼
Server ─ tmux-Session pro Projekt
   ├─ Claude Code  (schreibt Code auf Feature-Branch)
   │     └─ agy-bridge ──► Antigravity (reviewt den Diff)
   └─ Log der Bridge (rechte Pane)
```

## Inhalt

| Pfad | Was |
|---|---|
| `bridge/agy_bridge.py` | Eigene MCP-Bridge Claude Code → Antigravity (Details: `bridge/README.md`) |
| `tmux/tmux.conf` | tmux mit Maus, langem Verlauf und Farben |
| `scripts/setup.sh` | Einmalige Einrichtung auf Server oder WSL |
| `scripts/start-project.sh` | tmux-Session für ein Projekt starten oder wieder öffnen (`-t` Telegram, `-a <ordner>` Zusatzordner) |
| `scripts/start-hub.sh` | **Ein Befehl für alles:** Claude + Telegram in `~/Documents`, `~/Downloads` zusätzlich, Mac bleibt wach |
| `scripts/apply-templates.sh` | Vorlagen in ein Projekt-Repo kopieren |
| `scripts/install-global-rules.sh` | Globale Regeln in `~/.claude/CLAUDE.md`: Claude entscheidet **selbst**, wann es Antigravity reviewen lässt oder Arbeit abgibt (gilt für alle Projekte) |
| `templates/` | Code-Projekte: `CLAUDE.md`, `AGENTS.md`, `.claude/settings.json` |
| `templates/study/` | Studienordner (Reports, Abgaben): `CLAUDE.md` – mit `apply-templates.sh --study` |

## Schnellstart

### 1. Einmalig auf dem Server (oder in WSL)
```bash
git clone https://github.com/Mahimiu/cross-model-toolkit.git ~/cross-model-toolkit
cd ~/cross-model-toolkit
chmod +x scripts/*.sh
./scripts/setup.sh
```
`setup.sh` installiert tmux und git, verlinkt die tmux-Konfiguration und registriert die Bridge. Fehlt etwas (Claude Code, uv, agy), sagt dir das Skript, wo du es offiziell herbekommst. Danach führst du es einfach nochmal aus.

### 2. Telegram einmalig verbinden (in Claude Code)
1. Telegram → **@BotFather** → `/newbot` → Token kopieren
2. `claude` starten und dann:
   ```
   /plugin install telegram@claude-plugins-official
   /telegram:configure <token>
   ```
3. Claude Code beenden, dann `./scripts/start-project.sh <projekt> -t`
4. Dem Bot eine Nachricht schreiben → Pairing-Code → `/telegram:access pair <code>` und `/telegram:access policy allowlist`

### 3. Ein Projekt einrichten
```bash
git clone https://github.com/Mahimiu/HikePlanner.git ~/projects/HikePlanner
./scripts/apply-templates.sh ~/projects/HikePlanner
```
Danach die Platzhalter `<<...>>` in `CLAUDE.md` und `AGENTS.md` ausfüllen und in `.claude/settings.json` die Test-Befehle erlauben, z.B. `"Bash(npm test:*)"`, `"Bash(pytest:*)"`. Du kannst auch Claude bitten: *«Passe CLAUDE.md, AGENTS.md und settings.json an dieses Repo an.»*

### 4. Arbeiten
```bash
./scripts/start-project.sh HikePlanner -t    # mit Telegram
./scripts/start-project.sh ~/Documents/ZHAW/"Semester 7"/LEIKE -t   # beliebiger Ordner
# Ctrl+B, D  → rausgehen, läuft weiter
./scripts/start-project.sh HikePlanner       # später: wieder rein
tmux ls                                      # alle laufenden Projekte
```

## tmux-Spickzettel (immer zuerst `Ctrl+B`, loslassen, dann …)

| Taste | Wirkung |
|---|---|
| `D` | Rausgehen, Session läuft weiter ⭐ |
| `\|` / `-` | Pane links/rechts bzw. oben/unten teilen |
| Pfeile | Zwischen Panes wechseln |
| `C` / `1`–`9` | Neues Fenster / zu Fenster springen |
| `[` | Scroll-Modus (`Q` beendet ihn); mit Maus geht scrollen auch direkt |
| `r` | tmux.conf neu laden |

⚠️ `exit` oder `Ctrl+D` **beendet** die Session. `Ctrl+C` in der Claude-Pane bricht Claude ab.

## Wichtige Regeln

- **Ein Telegram-Bot pro laufender Session.** Ein Bot kann nur von einer Session gleichzeitig abgefragt werden. `start-project.sh … -t` erkennt eine andere Telegram-Session (auch von Hand gestartete) und beendet sie nach Rückfrage, damit der Bot zum neuen Projekt wechselt.
- **Hub-Kurzbefehl:** `echo 'alias hub="$HOME/cross-model-toolkit/scripts/start-hub.sh"' >> ~/.zshrc`, danach einfach `hub` (läuft Claude nicht mehr, wird es automatisch neu gestartet; `hub -n` = frischer Chat). Legt beim ersten Start `~/Documents/CLAUDE.md` mit Regeln an (Projekt-Präfix, Downloads nur lesen, Bachelorarbeit nur lesen).
- **Kurzbefehl:** `echo 'alias cm="$HOME/cross-model-toolkit/scripts/start-project.sh"' >> ~/.zshrc`, danach z.B. `cm . -t` im Projektordner.
- **Kein `--dangerously-skip-permissions`** auf dem eigenen PC. Erlaubt wird gezielt über `.claude/settings.json`.
- **Nie direkt auf `main`.** Claude arbeitet auf Feature-Branches, und du mergst nach dem Review.
- **Bridge aktualisieren:** `cd ~/cross-model-toolkit && git pull`. Die Bridge läuft direkt aus dem Repo, die neue Version gilt also sofort für alle Projekte.
