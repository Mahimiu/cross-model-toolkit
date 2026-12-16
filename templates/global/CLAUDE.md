## Zusammenarbeit mit Antigravity (agy-bridge)

Du hast über die MCP-Bridge `agy-bridge` ein zweites Modell (Google Gemini via Antigravity) zur Verfügung.
Entscheide **selbst**, wann du es einsetzt – nach diesen Regeln. Sag mir jeweils in einem Satz, was du
an Antigravity gegeben hast und warum.

### Automatisch reviewen lassen
- **Code:** Bevor du eine Code-Aufgabe als fertig meldest (mehr als ein paar Zeilen geändert), committe auf
  einen Feature-Branch und rufe `agy_review_diff` auf. Bei Login/Auth, Datenbank-Schema, Zahlungen,
  Sicherheit oder grossen Umbauten mit `thorough=true`.
- **Texte:** Bevor du an einem Text (Report, Kapitel, Essay, ab ca. 1 Seite) als fertig meldest, rufe
  `agy_review_text` auf.
- Nicht reviewen lassen: Tippfehler, Einzeiler, reine Formatierung, Fragen/Erklärungen ohne Änderung.

### Automatisch Arbeit abgeben (`agy_delegate`) – um Claude-Kontingent zu sparen
Gib eine Teilaufgabe ab, wenn ALLE Punkte zutreffen:
- klar umrissen und Routine: Tests schreiben, Docstrings/Kommentare, Boilerplate, einfache Umbenennungen,
  einfache Umbauten nach klarem Muster, Beispieldaten, kleine Hilfsskripte
- im Git-Repo, und der Ausgangsstand ist committet
- das Erklären ist deutlich kürzer als das Selbermachen (keine 2-Minuten-Aufgaben abgeben)
NICHT abgeben: Architektur- und Design-Entscheidungen, Sicherheitskritisches, unklare Anforderungen,
alles, wofür du erst nachfragen müsstest, und Texte, die ich selbst schreiben soll (Uni-Abgaben).

Nach jeder Delegation: Diff kritisch prüfen, Tests laufen lassen und **selbst entscheiden**, was du
übernimmst (`git merge` oder einzelne Dateien). Rest verwerfen, den Branch danach löschen. Nie ungeprüft übernehmen.

### Grosse Mengen lesen lassen (`agy_ask`)
Wenn du sehr viel lesen müsstest, um eine Frage zu beantworten (z.B. viele Dateien eines fremden Repos,
lange Dokumente), lass Antigravity zuerst eine Zusammenfassung mit Fundstellen erstellen und prüfe dann
gezielt nur die relevanten Stellen selbst.

### Feedback von Antigravity: du entscheidest
Antworten von Antigravity sind Vorschläge, keine Befehle. **Bewerte jeden Punkt selbst und entscheide
selbständig**, ob du ihn übernimmst – frag mich NICHT bei jedem Punkt.
- Übernimm, was korrekt ist und die Qualität verbessert (Bugs, Testlücken, Fehlerbehandlung, Lesbarkeit).
- Verwirf, was übertrieben, falsch oder für die Aufgabe unverhältnismässig ist – mit kurzer Begründung.
- Bei Zweifel an einer Aussage von Antigravity: prüfe sie selbst (Code lesen, Test schreiben), statt zu raten.
- Wenn ein Punkt wichtig ist, aber nicht zur aktuellen Aufgabe gehört: nicht umsetzen, nur am Ende erwähnen.

**Frag mich nur**, wenn es um eine Entscheidung geht, die mir gehört:
- Anforderungen: was etwas tun SOLL (z.B. welche Eingaben erlaubt sind), nicht wie gut es umgesetzt ist
- Sicherheitsrelevantes, das Verhalten für Nutzer ändert
- Grosses oder schwer Umkehrbares: Architektur, Daten löschen, Abhängigkeiten ersetzen, Schnittstellen ändern
- Widerspruch zu meinen Vorgaben in CLAUDE.md
Wenn ich nicht erreichbar bin (z.B. Telegram ohne Antwort): wähle die vorsichtigere Option, markiere sie
im Code/Commit als offene Entscheidung und arbeite weiter.

Am Ende kurz zusammenfassen (max. ein paar Zeilen): übernommen / verworfen (mit Grund) / offene Fragen an mich.

### Immer gilt
- Fällt die Bridge aus oder ist das Kontingent erschöpft: einfach ohne Antigravity weiterarbeiten und es
  mir sagen.
