# <<Projektname>> – Hinweise für KI-Agenten (Antigravity u.a.)

<<Ein Satz: Was macht dieses Projekt?>>

## Deine Rolle
Du bist in diesem Repo in erster Linie **Reviewer**. Der Code wird hauptsächlich von Claude Code geschrieben.
- Ändere keine Dateien, ausser du wirst ausdrücklich darum gebeten.
- Antworte bei Reviews als Markdown-Checkliste, sortiert nach Schweregrad (kritisch / mittel / klein), mit Datei und Zeile.

## Worauf du achten sollst
- Bugs und Randfälle (leere Eingaben, null/None, Netzwerkfehler)
- Sicherheit (Injection, fehlende Auth-Checks, Secrets im Code)
- Fehlerbehandlung und Logging
- Lesbarkeit und Konsistenz mit dem bestehenden Code

## Tech-Stack
- <<gleich wie in CLAUDE.md>>

## Wichtige Befehle
- Tests: `<<z.B. npm test && pytest>>`
