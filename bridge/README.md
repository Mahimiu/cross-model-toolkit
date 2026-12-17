# agy-bridge – deine eigene Claude Code ↔ Antigravity Bridge

Eine einzige Python-Datei (`agy_bridge.py`, ca. 230 Zeilen). Über sie kann Claude Code Antigravity (`agy`) als Reviewer und für Zweitmeinungen nutzen.

## Was sie kann

| Tool | Wofür |
|---|---|
| `agy_ask(question, directory, thorough=False)` | Antigravity eine Frage zum Projekt stellen |
| `agy_review_diff(directory, base="main", focus="", thorough=False, requirements="")` | Die Bridge holt selbst `git diff <base>` und lässt Antigravity den Diff reviewen. Mit `requirements=<pfad>` prüft agy zusätzlich gegen die Aufgabenstellung/Spezifikation |
| `agy_review_text(file, focus="", audience="", thorough=False, materials="")` | Feedback zu einem Text (Report, Kapitel, Essay) – Struktur, Argumentation, Belege, Verständlichkeit, Sprache. Schreibt **nicht** um. Nur Textdateien (`.md`, `.txt`, `.tex` …), Word/PDF vorher mit `pandoc` umwandeln. Mit `materials=<ordner>` liest agy die Unterlagen selbst und prüft, ob der Inhalt stimmt (Faktencheck) |
| `agy_delegate(directory, task, base="HEAD", thorough=False)` | **Fleissarbeit abgeben** (Tests, Docstrings, einfache Umbauten), um Claude-Kontingent zu sparen. agy arbeitet in einer **separaten Git-Kopie** (Worktree) auf einem Branch `agy/…` mit `--mode accept-edits`; dein Arbeitsordner bleibt unverändert. Ergebnis kommt als Diff zurück, übernehmen mit `git merge` |

## Sicherheit (warum das sicherer ist als fremde Bridges)

- **Ordner-Freigabe:** Nur Ordner unter `AGY_BRIDGE_ALLOWED_ROOTS` sind erlaubt. Ohne diese Einstellung lehnt die Bridge alles ab. Tricks wie `../` und Symlinks werden aufgelöst und abgefangen.
- **Nur-Lese-Modus:** `agy` läuft bei ask/review immer mit `--mode plan` (nur `agy_delegate` darf schreiben – und nur in einer separaten Git-Kopie) und nie mit `--dangerously-skip-permissions`. Damit greift der Auto-Modus von agy (Dateien ändern ohne zu fragen) bei der Bridge nicht.
- **Kein Slash-Befehl am Anfang:** Der Prompt beginnt immer mit festem Text. `--disable-slash-commands` wird bewusst nicht verwendet, weil es laut agy `--mode plan` wirkungslos macht.
- **`agy_delegate` abgesichert:** läuft mit `--sandbox` und Freigaben **nur für diese Sitzung** über `--settings` (deine globale agy-Konfiguration bleibt unverändert):
  - **Schreiben nur in der Arbeitskopie:** `write_file(<arbeitskopie>)` erlaubt, `write_file(~)` sowie Programmordner (`/Applications`, `/Library`, `/opt`, `/usr/local` …) gesperrt. Sperren haben bei agy Vorrang.
  - **Arbeitskopie ausserhalb des Benutzerordners** (System-Temp-Ordner), damit die Sperre greifen kann.
  - **Befehle:** nur Lese-Befehle (`ls`, `cat`, `grep`, `find` …) und `mkdir`. Gesperrt sind u.a. `rm`, `curl`, `pip`, `git push/commit/reset`.
  - Hintergrund: Andere haben gemessen, dass `--sandbox` allein agy nicht zuverlässig einsperrt. Darum die zusätzlichen Schreibregeln.
- **Alarm bei Änderungen im Benutzerordner:** Vor und nach jedem agy-Aufruf prüft die Bridge `~/.zshrc`, `~/.ssh`, `~/Library/LaunchAgents` u.ä. sowie neue Dateien direkt im Benutzerordner. Ändert sich etwas, steht eine 🚨-Warnung in der Antwort.
- **Wächter:** Vor und nach jedem Aufruf vergleicht die Bridge `git status`. Hat sich etwas verändert, steht eine deutliche Warnung in der Antwort.
- **Nur Gemini:** Als Modell sind nur `gemini-…` erlaubt, damit Claude nicht seinen eigenen Code reviewt.
- **Kein Shell-Aufruf:** Argumente gehen als Liste an `agy`, ohne `shell=True`.
- **Git-Ref-Prüfung:** Refs wie `--output=...` werden abgelehnt, damit niemand Optionen einschleusen kann.
- **Kein stdin für agy:** Sonst würde `agy` den Datenstrom zwischen Claude und der Bridge mitlesen.
- **Harte Zeitgrenze:** Bei einem Timeout wird der ganze Prozessbaum beendet.
- **Kein Netzwerk:** Keine Downloads, keine Telemetrie. Die Bridge ruft nur `agy` und `git` auf.
- **Protokoll:** Jeder Aufruf landet in `~/.agy-bridge/calls.log`.

Getestet mit einem Fake-`agy`: erlaubte und verbotene Ordner, `../`-Trick, eingeschleuste Git-Option und Timeout.

## Voraussetzungen

1. Die **Antigravity CLI** ist installiert (nicht nur die App!), und `agy --version` funktioniert im Terminal. Getestet mit **1.5.x**. Windows: `winget install Google.AntigravityCLI`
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
| `AGY_BRIDGE_MODEL` | `gemini-4-carbon-high` | Modell für normale Reviews (Namen aus `agy models`, nur `gemini-…`) |
| `AGY_BRIDGE_MODEL_THOROUGH` | `gemini-4-carbon-high` | Modell bei `thorough=true` (Reviews und anspruchsvolle Delegationen) |
| `AGY_BRIDGE_FALLBACK_MODEL` | `gemini-4-neon-high` | Wird einmal versucht, wenn das Kontingent des Hauptmodells erschöpft ist |
| `AGY_BRIDGE_DELEGATE_MODEL` | `gemini-4-neon-high` | Modell für `agy_delegate` (Fleissarbeit, schont Kontingent) |
| `AGY_BRIDGE_DELEGATE_TIMEOUT` | `1200` | Max. Sekunden für `agy_delegate` |
| `AGY_BRIDGE_WORKTREE_DIR` | System-Temp-Ordner `/agy-bridge-worktrees` | Wo die temporären Kopien angelegt werden. Muss **ausserhalb** des Benutzerordners liegen |
| `AGY_BRIDGE_DELEGATE_ALLOW_TESTS` | *(aus)* | `1` = agy darf bei `agy_delegate` auch `pytest`/`npm test` ausführen (in der Sandbox) |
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
- **`--mode plan` noch nicht mit echtem agy geprüft:** Laut `agy --help` ist das der Planungsmodus. Prüf nach dem ersten echten Lauf mit `git status`, dass wirklich nichts verändert wurde.
- **Limit-Erkennung ist geraten:** Die Bridge erkennt ein erschöpftes Kontingent an Wörtern wie «quota», «rate limit» oder «429» in der Fehlermeldung. Wie agy das genau meldet, sehen wir erst im Ernstfall.
- **Nur getrackte Änderungen:** `git diff` zeigt nur Änderungen an Dateien, die Git schon kennt. Neue Dateien musst du vorher mit `git add` hinzufügen. Dann vergleicht `git diff main` den Arbeitsstand mit main, inklusive gestagter Änderungen.
- **Altes `agy` ohne `--output-format json`:** Ältere Versionen schreiben ihre Antwort ins Terminal statt auf stdout. Dann kommt eine leere Antwort zurück. Lösung: `agy` aktualisieren.
