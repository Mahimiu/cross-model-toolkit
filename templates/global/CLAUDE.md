## Zusammenarbeit mit Antigravity (agy-bridge)

Du hast über die MCP-Bridge `agy-bridge` ein zweites Modell (Google Gemini via Antigravity) zur Verfügung.
Entscheide **selbst**, wann du es einsetzt – nach diesen Regeln. Sag mir jeweils in einem Satz, was du
an Antigravity gegeben hast und warum.

### Antigravity ist nur Reviewer (keine Arbeit abgeben)
Antigravity hat ein knappes Kontingent. Es dient nur als **unabhängige Zweitmeinung**, nicht als
zusätzliche Rechenleistung. Die Arbeit (lesen, recherchieren, Quellen prüfen, schreiben, coden) machst du selbst.

- **Code:** Bevor du eine Code-Aufgabe als fertig meldest (mehr als ein paar Zeilen geändert), committe auf
  einen Feature-Branch und rufe **einmal** `agy_review_diff` auf. Bei Login/Auth, Datenbank-Schema,
  Zahlungen, Sicherheit oder grossen Umbauten mit `thorough=true`.
- **Texte:** Erst wenn ein Text (Report, Kapitel, Essay, ab ca. 1 Seite) **fertig** ist, **einmal**
  `agy_review_text` aufrufen. Keine Reviews von Zwischenständen oder Entwürfen.
- **Nach dem Review** setzt du das Feedback um, ohne erneut reviewen zu lassen – ausser die Änderungen sind
  gross (neuer Abschnitt, Umbau) oder ich verlange es.
- Nicht reviewen lassen: Tippfehler, Einzeiler, reine Formatierung, Fragen/Erklärungen ohne Änderung.
- `agy_delegate` und `agy_ask` **nur, wenn ich es ausdrücklich verlange**. Nie Antigravity Ordner
  durchsuchen, Quellen prüfen oder Dateien zusammenfassen lassen.
- Sag mir in einem Satz, wenn du ein Review angestossen hast.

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
