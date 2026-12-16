# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.2,<2"]
# ///
"""
agy_bridge.py – eine minimale, selbst geschriebene MCP-Bridge
Claude Code  ->  Antigravity CLI (agy)

Ziel: so wenig Code, dass du alles selbst lesen kannst.

Sicherheitsprinzipien
  1. Nur Ordner unter AGY_BRIDGE_ALLOWED_ROOTS sind erlaubt (ohne Einstellung: alles verboten).
  2. agy läuft IMMER mit --mode plan (nur lesen/planen, keine Änderungen) und
     NIE mit --dangerously-skip-permissions.
  3. Der Prompt beginnt immer mit festem Text, nie mit "/" (keine Slash-Befehle von aussen).
     Hinweis: --disable-slash-commands wird bewusst NICHT verwendet – laut agy macht es
     --mode plan wirkungslos ("--mode plan has no effect while slash command expansion is disabled").
  3b. Wächter: Vor und nach jedem Aufruf wird `git status` verglichen. Hat agy trotzdem
     etwas verändert, steht eine deutliche Warnung in der Antwort.
  4. Kein shell=True – Argumente gehen als Liste an agy, keine Shell-Injection möglich.
  5. agy bekommt kein stdin (sonst würde es den MCP-Datenstrom von Claude "stehlen").
  6. Harte Zeitgrenze; bei Timeout wird der ganze Prozessbaum beendet.
  7. Nur Gemini-Modelle erlaubt – Claude soll nicht seinen eigenen Code reviewen.
  8. Jeder Aufruf wird in ~/.agy-bridge/calls.log protokolliert (ohne kompletten Prompt).
  9. Keine Netzwerk-Anfragen, keine Downloads – die Bridge ruft nur `agy` und `git diff` auf.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------- Konfiguration
AGY = os.environ.get("AGY_BRIDGE_AGY_PATH") or shutil.which("agy")
TIMEOUT = max(60, int(os.environ.get("AGY_BRIDGE_TIMEOUT", "600")))  # Sekunden
MAX_CHARS = int(os.environ.get("AGY_BRIDGE_MAX_CHARS", "24000"))     # max. Prompt-Länge
# Modellnamen wie `agy models` sie anzeigt – die Denkstufe steckt im Namen (…-high, …-xhigh).
MODEL = os.environ.get("AGY_BRIDGE_MODEL", "gemini-4-carbon-high")
MODEL_THOROUGH = os.environ.get("AGY_BRIDGE_MODEL_THOROUGH", "gemini-4-neon-xhigh")
FALLBACK_MODEL = os.environ.get("AGY_BRIDGE_FALLBACK_MODEL", "gemini-4-neon-high")
ALLOWED_ROOTS = [
    Path(p).expanduser().resolve()
    for p in os.environ.get("AGY_BRIDGE_ALLOWED_ROOTS", "").split(os.pathsep)
    if p.strip()
]
LOG_FILE = Path(
    os.environ.get("AGY_BRIDGE_LOG", str(Path.home() / ".agy-bridge" / "calls.log"))
).expanduser()

# Git-Refs wie "main", "origin/main", "HEAD~3" – aber nie etwas, das mit "-" beginnt
# (sonst könnte jemand Optionen wie --output=... einschleusen).
REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/~^-]{0,99}$")
MODEL_RE = re.compile(r"^gemini-[a-z0-9.-]{1,60}$")       # Prinzip 7
# Woran wir erkennen, dass das Kontingent/Limit erreicht ist -> einmal mit Reserve-Modell
QUOTA_RE = re.compile(r"quota|rate.?limit|resource.?exhausted|\b429\b|usage limit", re.I)

IS_WINDOWS = os.name == "nt"

# Im Plan-Modus legt agy seine Ausarbeitung als Datei ab statt sie in "response" zu schreiben:
#   ~/.gemini/antigravity-cli/brain/<conversation_id>/implementation_plan.md
AGY_BRAIN_DIR = Path(
    os.environ.get("AGY_BRIDGE_BRAIN_DIR", str(Path.home() / ".gemini" / "antigravity-cli" / "brain"))
).expanduser()
UUID_RE = re.compile(r"^[0-9a-fA-F-]{8,64}$")
MAX_PLAN_CHARS = 30000

READ_ONLY_NOTE = (
    "WICHTIG: Ändere KEINE Dateien und führe KEINE Befehle aus, die etwas verändern. "
    "Antworte nur mit Text."
)

mcp = FastMCP("agy-bridge")


# ---------------------------------------------------------------- Hilfsfunktionen
def _log(entry: dict) -> None:
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        entry["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass  # Logging darf die Bridge nie zum Absturz bringen


def _check_config() -> None:
    for name, value in (("AGY_BRIDGE_MODEL", MODEL), ("AGY_BRIDGE_MODEL_THOROUGH", MODEL_THOROUGH),
                        ("AGY_BRIDGE_FALLBACK_MODEL", FALLBACK_MODEL)):
        if value and not MODEL_RE.match(value):
            raise ValueError(f"{name}={value!r} ist nicht erlaubt (nur Gemini-Modelle, z.B. gemini-4-carbon-high).")


def _check_dir(directory: str) -> Path:
    """Erlaubt nur existierende Ordner innerhalb der freigegebenen Wurzeln."""
    if not ALLOWED_ROOTS:
        raise ValueError(
            "Keine Ordner freigegeben. Setze AGY_BRIDGE_ALLOWED_ROOTS "
            "(mehrere Pfade mit ';' unter Windows bzw. ':' unter macOS/Linux)."
        )
    path = Path(directory).expanduser().resolve()  # löst auch ../ und Symlinks auf
    if not path.is_dir():
        raise ValueError(f"Ordner existiert nicht: {path}")
    if not any(path == root or path.is_relative_to(root) for root in ALLOWED_ROOTS):
        raise ValueError(f"Ordner ist nicht freigegeben: {path}")
    return path


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n\n[... gekürzt, {len(text) - limit} Zeichen weggelassen ...]"


def _kill_tree(proc: subprocess.Popen) -> None:
    try:
        if IS_WINDOWS:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, ProcessLookupError):
        pass
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def _plan_artifacts(conversation_id) -> str:
    """Liest Markdown-Dateien, die agy im Plan-Modus für diese Unterhaltung abgelegt hat."""
    if not isinstance(conversation_id, str) or not UUID_RE.match(conversation_id):
        return ""  # nur echte IDs – verhindert Pfade wie ../../
    folder = AGY_BRAIN_DIR / conversation_id
    if not folder.is_dir():
        return ""
    parts = []
    for f in sorted(folder.glob("*.md")):  # nur direkt im Ordner, nicht .system_generated/
        try:
            text = f.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if text:
            parts.append(f"\n\n---\n**Inhalt von `{f.name}` (von agy im Plan-Modus erstellt):**\n\n"
                         + _truncate(text, MAX_PLAN_CHARS))
    return "".join(parts)


def _call_agy(prompt: str, cwd: Path, model: str) -> tuple[int, str | None, str, str]:
    """Ein einzelner agy-Aufruf. Gibt (returncode, response, extra_hinweis, stderr) zurück."""
    args = [
        AGY,
        "--print", prompt,
        "--output-format", "json",
        "--mode", "plan",                       # Prinzip 2: nur lesen/planen
        "--model", model,                       # Denkstufe steckt im Modellnamen
        "--print-timeout", f"{TIMEOUT - 30}s",  # agy soll vor unserer harten Grenze aufhören
    ]
    popen_kwargs: dict = dict(
        cwd=str(cwd),
        stdin=subprocess.DEVNULL,   # Prinzip 5
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if IS_WINDOWS:
        popen_kwargs["creationflags"] = (
            subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        )
    else:
        popen_kwargs["start_new_session"] = True  # eigene Prozessgruppe -> sauber killbar

    proc = subprocess.Popen(args, **popen_kwargs)  # Prinzip 4: Liste, kein shell=True
    try:
        stdout, stderr = proc.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        raise RuntimeError(f"agy ({model}) hat nach {TIMEOUT}s nicht geantwortet und wurde beendet.")

    response, extra, rc = None, "", proc.returncode
    try:
        data = json.loads(stdout)
        response = data.get("response")
        extra += _plan_artifacts(data.get("conversation_id"))
        status = data.get("status")
        if status and status != "SUCCESS":
            rc = rc or 1  # agy meldet Misserfolg, auch wenn der Exit-Code 0 ist
            stderr = f"status={status}\n{stderr}"
        if data.get("finished_reason"):
            extra = f"\n\n[Hinweis: agy hat vorzeitig aufgehört – {data['finished_reason']}]"
    except (json.JSONDecodeError, AttributeError):
        response = stdout.strip() or None  # Fallback: Rohtext
    return rc, response, extra, stderr


def _git_state(cwd: Path) -> str | None:
    """Fingerabdruck des Arbeitsverzeichnisses (None, wenn kein Git-Repo)."""
    git = shutil.which("git")
    if not git:
        return None
    r = subprocess.run(
        [git, "status", "--porcelain=v1", "--untracked-files=all"],
        cwd=str(cwd), stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=60,
    )
    return r.stdout if r.returncode == 0 else None


def _run_agy(prompt: str, cwd: Path, tool: str, thorough: bool = False) -> str:
    if not AGY:
        raise RuntimeError("`agy` nicht gefunden. Ist die Antigravity CLI installiert und `agy` im PATH?")
    _check_config()

    prompt = _truncate(prompt, MAX_CHARS)
    if prompt.lstrip().startswith("/"):
        prompt = "Anfrage: " + prompt  # nie mit Slash-Befehl beginnen (Prinzip 3)
    before = _git_state(cwd)
    primary = MODEL_THOROUGH if thorough else MODEL
    models = [primary] + ([FALLBACK_MODEL] if FALLBACK_MODEL and FALLBACK_MODEL != primary else [])

    for i, model in enumerate(models):
        started = time.monotonic()
        rc, response, extra, stderr = _call_agy(prompt, cwd, model)
        _log({
            "tool": tool, "cwd": str(cwd), "model": model, "thorough": thorough,
            "prompt_chars": len(prompt), "prompt_start": prompt[:120],
            "returncode": rc, "seconds": round(time.monotonic() - started, 1),
        })
        after = _git_state(cwd)
        if before is not None and after != before:
            _log({"tool": tool, "cwd": str(cwd), "WARNUNG": "Arbeitsverzeichnis wurde verändert"})
            extra += ("\n\n⚠️ WARNUNG DER BRIDGE: Während dieses Aufrufs hat sich `git status` im Repo "
                      "verändert. agy hat möglicherweise Dateien geändert. Prüfe `git status` / `git diff`, "
                      "bevor du weiterarbeitest, und melde das dem Nutzer.")
            before = after
        if rc == 0 and response:
            used = f"[Antwort von {model}]\n\n"
            if i > 0:
                used = f"[Antwort von Reserve-Modell {model} – {models[0]} war nicht verfügbar]\n\n"
            return used + response + extra

        # Kontingent erschöpft? Dann (einmal) mit dem Reserve-Modell versuchen.
        if i + 1 < len(models) and QUOTA_RE.search(f"{response or ''}\n{stderr}"):
            continue
        raise RuntimeError(
            f"agy ({model}) returncode={rc}\n"
            f"{_truncate(response or '', 4000)}\n--- stderr ---\n{_truncate(stderr, 2000)}"
        )
    raise RuntimeError("Kein Modell hat geantwortet.")  # sollte nie erreicht werden


# ---------------------------------------------------------------- MCP-Tools
@mcp.tool()
def agy_ask(question: str, directory: str, thorough: bool = False) -> str:
    """Stellt Antigravity (Gemini) eine Frage zu einem Projekt und gibt die Antwort zurück.
    Nur lesend – für Zweitmeinungen, Erklärungen, Architekturfragen.

    question:  die Frage an Antigravity
    directory: absoluter Pfad zum Projektordner (muss freigegeben sein)
    thorough:  true = tieferes Nachdenken (langsamer, mehr Kontingent)
    """
    cwd = _check_dir(directory)
    return _run_agy(f"{READ_ONLY_NOTE}\n\n{question}", cwd, "agy_ask", thorough)


@mcp.tool()
def agy_review_diff(directory: str, base: str = "main", focus: str = "", thorough: bool = False) -> str:
    """Lässt Antigravity die Änderungen gegenüber einem Git-Branch reviewen.
    Die Bridge erzeugt den Diff selbst (git diff <base>) und schickt ihn an agy.

    directory: absoluter Pfad zum Git-Repo (muss freigegeben sein)
    base:      Vergleichs-Branch/Commit, z.B. "main" oder "HEAD~1"
    focus:     optional, worauf besonders geachtet werden soll (z.B. "Sicherheit")
    thorough:  true für heikle Änderungen (Auth, Datenbank, Zahlungen, grosse Umbauten)
    """
    cwd = _check_dir(directory)
    if not REF_RE.match(base):
        raise ValueError(f"Ungültiger Git-Ref: {base!r}")

    git = shutil.which("git")
    if not git:
        raise RuntimeError("git nicht gefunden.")
    diff = subprocess.run(
        [git, "diff", "--no-ext-diff", "--no-color", base, "--"],
        cwd=str(cwd), stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=60,
    )
    if diff.returncode != 0:
        raise RuntimeError(f"git diff fehlgeschlagen:\n{diff.stderr.strip()}")
    if not diff.stdout.strip():
        return f"Keine Änderungen gegenüber {base}."

    prompt = (
        f"{READ_ONLY_NOTE}\n\n"
        "Du bist ein strenger Code-Reviewer. Prüfe den folgenden Git-Diff auf "
        "Bugs, Sicherheitsprobleme, fehlende Fehlerbehandlung und Lesbarkeit. "
        "Antworte als Markdown-Checkliste, sortiert nach Schweregrad "
        "(kritisch / mittel / klein), jeweils mit Datei und Zeile.\n"
        + (f"Besonderer Fokus: {focus}\n" if focus else "")
        + "\n```diff\n" + diff.stdout + "\n```"
    )
    return _run_agy(prompt, cwd, "agy_review_diff", thorough)


TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".tex", ".rst", ".adoc", ".org", ".qmd", ".rmd"}
MAX_TEXT_CHARS = int(os.environ.get("AGY_BRIDGE_MAX_TEXT_CHARS", "60000"))


@mcp.tool()
def agy_review_text(file: str, focus: str = "", audience: str = "", thorough: bool = False) -> str:
    """Lässt Antigravity einen Text (Report, Kapitel, Essay, Folien-Skript) kritisch lesen
    und gibt Feedback – OHNE den Text umzuschreiben.

    file:     absoluter Pfad zu einer Textdatei (.md, .txt, .tex, …) in einem freigegebenen Ordner.
              Word/PDF vorher umwandeln, z.B.: pandoc bericht.docx -o bericht.md
    focus:    optional, z.B. "Argumentation in Kapitel 3" oder "roter Faden"
    audience: optional, z.B. "Dozierende ZHAW, Modul Business IT Strategy"
    thorough: true für wichtige Abgaben (Bachelorarbeit, benotete Reports)
    """
    path = Path(file).expanduser().resolve()
    _check_dir(str(path.parent))  # gleiche Ordner-Freigabe wie bei den anderen Tools
    if not path.is_file():
        raise ValueError(f"Datei nicht gefunden: {path}")
    if path.suffix.lower() not in TEXT_SUFFIXES:
        raise ValueError(
            f"{path.suffix or 'Dateien ohne Endung'} wird nicht unterstützt. Erlaubt: {sorted(TEXT_SUFFIXES)}. "
            "Word/PDF vorher umwandeln, z.B. `pandoc datei.docx -o datei.md`."
        )
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.strip():
        return "Die Datei ist leer."
    shortened = len(text) > MAX_TEXT_CHARS
    text = _truncate(text, MAX_TEXT_CHARS)

    prompt = (
        f"{READ_ONLY_NOTE}\n\n"
        "Du bist ein strenger, fairer Gutachter für Studien- und Fachtexte. Lies den folgenden Text "
        "und gib Feedback. Schreibe den Text NICHT um und liefere keine fertigen Ersatzpassagen – "
        "nur konkrete Hinweise, damit die Autorin/der Autor selbst überarbeitet.\n\n"
        "Prüfe:\n"
        "1. Struktur und roter Faden (Gliederung, Übergänge, passt die Einleitung zum Fazit?)\n"
        "2. Argumentation (Behauptungen ohne Begründung, Widersprüche, Lücken, Zirkelschlüsse)\n"
        "3. Belege (fehlende Quellen, unbelegte Zahlen, Aussagen, die eine Quelle bräuchten)\n"
        "4. Verständlichkeit (unklare Sätze, undefinierte Fachbegriffe, zu lange Sätze)\n"
        "5. Sprache (Rechtschreibung, Grammatik, Stil – nur auffällige Stellen)\n\n"
        "Antworte in der Sprache des Textes als Markdown-Liste, sortiert nach Wichtigkeit "
        "(wichtig / mittel / klein). Nenne bei jedem Punkt die Stelle (Überschrift oder kurzes Zitat "
        "von max. 10 Wörtern). Schliesse mit den 3 wirksamsten nächsten Schritten.\n"
        + (f"Besonderer Fokus: {focus}\n" if focus else "")
        + (f"Zielpublikum: {audience}\n" if audience else "")
        + ("Hinweis: Der Text wurde gekürzt, beurteile nur den sichtbaren Teil.\n" if shortened else "")
        + f"\n--- TEXT: {path.name} ---\n{text}\n--- ENDE TEXT ---"
    )
    return _run_agy(prompt, path.parent, "agy_review_text", thorough)


if __name__ == "__main__":
    if not ALLOWED_ROOTS:
        print("[agy-bridge] Warnung: AGY_BRIDGE_ALLOWED_ROOTS ist leer – alle Aufrufe werden abgelehnt.",
              file=sys.stderr)
    mcp.run()  # stdio-Transport
