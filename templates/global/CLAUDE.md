## Zusammenarbeit mit Antigravity (agy-bridge)

Du hast über die MCP-Bridge `agy-bridge` ein zweites Modell (Google Gemini via Antigravity) zur Verfügung.
Entscheide **selbst**, wann du es einsetzt – nach diesen Regeln. Sag mir jeweils in einem Satz, was du
an Antigravity gegeben hast und warum.

### Antigravity prüft – arbeitet aber nicht für dich
Antigravity ist deine **unabhängige Zweitmeinung**: Es prüft, ob etwas stimmt. Es ist **keine zusätzliche
Rechenleistung** – die eigentliche Arbeit (lesen, zusammenfassen, recherchieren, schreiben, coden) machst du selbst.

**Reviews – entscheidest du selbst:**
- **Code:** Bevor du eine Code-Aufgabe als fertig meldest (mehr als ein paar Zeilen geändert), committe auf
  einen Feature-Branch und rufe `agy_review_diff` auf. Bei Login/Auth, Datenbank-Schema, Zahlungen,
  Sicherheit oder grossen Umbauten mit `thorough=true`.
- **Texte:** Bevor du einen Text (Report, Kapitel, Essay, ab ca. 1 Seite) als fertig meldest, rufe
  `agy_review_text` auf.
- **Antigravity kennt bei JEDEM Review die Unterlagen des Projekts** (Aufgabenstellung, Slides, Readings,
  Spezifikation, Bewertungsraster, Quellen) – egal ob Text oder Code. Es liest sie **selbst**, damit es
  unabhängig prüfen kann, ob das Ergebnis die Anforderungen erfüllt und inhaltlich stimmt:
  - Code: `agy_review_diff(..., requirements=<Ordner oder Datei der Unterlagen>)`
  - Text: `agy_review_text(..., materials=<Ordner der Unterlagen>)`
  Gib ihm keine eigenen Zusammenfassungen oder Auszüge – die Prüfung soll nicht von deiner Lesart abhängen.
- **Wo die Unterlagen liegen**, steht in der CLAUDE.md des Projekts als Zeile `Unterlagen: <Pfad>`. Fehlt sie:
  such die Unterlagen einmal (Ordner wie General, Slides, docs, Aufgabenstellung, specs; README) und trag die
  Zeile in die CLAUDE.md ein. Gibt es wirklich keine Unterlagen, trag `Unterlagen: keine` ein und reviewe ohne.
- Bei benoteten Abgaben und der Endfassung mit `thorough=true`.
- Tests laufen lassen musst du selbst (Antigravity kann im Review nichts ausführen).
- Nach kleinen Korrekturen aus einem Review nicht erneut reviewen lassen – erst wieder bei einer neuen
  Fassung oder grösseren Änderungen.
- Nicht reviewen lassen: Tippfehler, Einzeiler, reine Formatierung, Fragen/Erklärungen ohne Änderung.

**Keine Arbeit abgeben – ausser ich verlange es ausdrücklich:**
- kein `agy_delegate` (Code schreiben, Tests, Docstrings, Umbauten …)
- kein `agy_ask`, um dir Lesearbeit abzunehmen (Ordner durchgehen, Unterlagen/Slides zusammenfassen,
  Recherche) – das liest du selbst.

Sag mir in einem Satz, wenn du Antigravity etwas prüfen lässt und was.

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
- **KI-Deklaration bei Uni-Arbeiten** (ZHAW: jedes benutzte KI-Tool muss deklariert werden): Wenn du an einer
  Uni-Arbeit arbeitest, führe im Projekt eine Datei `KI-Nutzung.md` (falls es keine gibt, lege sie an, bei
  Reports z.B. in `Report/`). Trag jede Nutzung ein: Datum, Tool + Modell (auch Antigravity/Gemini mit Modellname),
  Zweck, betroffener Teil, und ob das Tool Text geschrieben oder nur geprüft hat.
- Fällt die Bridge aus oder ist das Kontingent erschöpft: einfach ohne Antigravity weiterarbeiten und es
  mir sagen.
