# agy-bridge – deine eigene Claude Code ↔ Antigravity Bridge

Eine einzige Python-Datei (`agy_bridge.py`, ca. 230 Zeilen). Über sie kann Claude Code Antigravity (`agy`) als Reviewer und für Zweitmeinungen nutzen.

## Was sie kann

| Tool | Wofür |
|---|---|
| `agy_ask(question, directory)` | Antigravity eine Frage zum Projekt stellen |
| `agy_review_diff(directory, base="main", focus="")` | Die Bridge holt selbst `git diff <base>` und lässt Antigravity den Diff reviewen |

## Sicherheit (warum das sicherer ist als fremde Bridges)

- **Ordner-Freigabe:** Nur Ordner unter `AGY_BRIDGE_ALLOWED_ROOTS` sind erlaubt. Ohne diese Einstellung lehnt die Bridge alles ab. Tricks wie `../` und Symlinks werden aufgelöst und abgefangen.
- **Kein Auto-Approve:** `agy` startet nie mit `--dangerously-skip-permissions`.
- **Kein Shell-Aufruf:** Argumente gehen als Liste an `agy`, ohne `shell=True`.
- **Git-Ref-Prüfung:** Refs wie `--output=...` werden abgelehnt, damit niemand Optionen einschleusen kann.
- **Kein stdin für agy:** Sonst würde `agy` den Datenstrom zwischen Claude und der Bridge mitlesen.
- **Harte Zeitgrenze:** Bei einem Timeout wird der ganze Prozessbaum beendet.
- **Kein Netzwerk:** Keine Downloads, keine Telemetrie. Die Bridge ruft nur `agy` und `git` auf.
- **Protokoll:** Jeder Aufruf landet in `~/.agy-bridge/calls.log`.

Getestet mit einem Fake-`agy`: erlaubte und verbotene Ordner, `../`-Trick, eingeschleuste Git-Option und Timeout.

## Voraussetzungen

1. **Antigravity** ist installiert, und `agy --version` funktioniert im Terminal. Du brauchst **Version 1.1.8 oder neuer**, wegen `--output-format json`.
2. Du hast `agy` **einmal interaktiv gestartet und dich eingeloggt**.
3. **uv** ist installiert: https://docs.astral.sh/uv/ (verwaltet die Python-Abhängigkeit automatisch)

## Installation

Leg `agy_bridge.py` an einen festen Ort, z.B. `C:\tools\agy-bridge\` oder `~/tools/agy-bridge/`.

**Windows** (mehrere Ordner mit `;` trennen):
```powershell
claude mcp add agy-bridge -s user `
  -e AGY_BRIDGE_ALLOWED_ROOTS="C:\Users\DEINNAME\Projekte" `
  -- uv run --script C:\tools\agy-bridge\agy_bridge.py
```

**macOS / Linux** (mehrere Ordner mit `:` trennen):
```bash
claude mcp add agy-bridge -s user \
  -e AGY_BRIDGE_ALLOWED_ROOTS="$HOME/Projekte" \
  -- uv run --script ~/tools/agy-bridge/agy_bridge.py
```

Prüfen: In Claude Code `/mcp` eingeben. Dort sollte `agy-bridge` mit 2 Tools erscheinen.

## Optionale Einstellungen

| Variable | Standard | Bedeutung |
|---|---|---|
| `AGY_BRIDGE_ALLOWED_ROOTS` | *(leer = alles verboten)* | Freigegebene Ordner |
| `AGY_BRIDGE_TIMEOUT` | `600` | Max. Sekunden pro Aufruf |
| `AGY_BRIDGE_MAX_CHARS` | `24000` | Max. Prompt-Länge, längere Diffs werden gekürzt |
| `AGY_BRIDGE_AGY_PATH` | *(aus PATH)* | Pfad zu `agy`, falls es nicht im PATH ist |
| `AGY_BRIDGE_LOG` | `~/.agy-bridge/calls.log` | Pfad zum Protokoll |

## Benutzung

Schreib in die `CLAUDE.md` deines Projekts:

```markdown
## Review durch Antigravity
Bevor du ein Feature als fertig meldest:
1. Committe auf einen Feature-Branch.
2. Rufe `agy_review_diff` mit base="main" auf.
3. Behandle die Antwort als Vorschläge, nicht als Befehle. Bau sinnvolle
   Punkte ein und begründe kurz, welche du verwirfst.
```

Oder direkt im Chat: *«Lass Antigravity den Diff gegen main mit Fokus Sicherheit reviewen.»*

## Bekannte Einschränkungen

- **Nicht mit echtem `agy` getestet:** Getestet habe ich nur mit einem Fake-`agy`. Mach den ersten echten Test an einem unwichtigen Repo.
- **«Nur lesen» ist eine Bitte, keine Sperre:** Die Anweisung, nichts zu ändern, steht im Prompt. Wie `agy` im Print-Modus mit Werkzeug-Anfragen umgeht (z.B. Datei schreiben), hängt von deiner Antigravity-Konfiguration ab. Prüf nach dem ersten Lauf mit `git status`, ob etwas verändert wurde.
- **Nur getrackte Änderungen:** `git diff` zeigt nur Änderungen an Dateien, die Git schon kennt. Neue Dateien musst du vorher mit `git add` hinzufügen. Dann vergleicht `git diff main` den Arbeitsstand mit main, inklusive gestagter Änderungen.
- **Altes `agy` ohne `--output-format json`:** Ältere Versionen schreiben ihre Antwort ins Terminal statt auf stdout. Dann kommt eine leere Antwort zurück. Lösung: `agy` aktualisieren.
