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
import tempfile
import time
from pathlib import Path

from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------- Konfiguration
AGY = os.environ.get("AGY_BRIDGE_AGY_PATH") or shutil.which("agy")
TIMEOUT = max(60, int(os.environ.get("AGY_BRIDGE_TIMEOUT", "600")))  # Sekunden
MAX_CHARS = int(os.environ.get("AGY_BRIDGE_MAX_CHARS", "24000"))     # max. Prompt-Länge
# Modellnamen wie `agy models` sie anzeigt – die Denkstufe steckt im Namen (…-high, …-xhigh).
MODEL = os.environ.get("AGY_BRIDGE_MODEL", "gemini-4-carbon-high")
MODEL_THOROUGH = os.environ.get("AGY_BRIDGE_MODEL_THOROUGH", "gemini-4-carbon-high")
FALLBACK_MODEL = os.environ.get("AGY_BRIDGE_FALLBACK_MODEL", "gemini-4-neon-high")
# agy_delegate: Fleissarbeit -> günstigeres Modell, längere Zeitgrenze
DELEGATE_MODEL = os.environ.get("AGY_BRIDGE_DELEGATE_MODEL", "gemini-4-neon-high")
DELEGATE_TIMEOUT = max(120, int(os.environ.get("AGY_BRIDGE_DELEGATE_TIMEOUT", "1200")))
# Was agy bei agy_delegate ohne Rückfrage ausführen darf (nur für diese Sitzung, via --settings;
# deine globale ~/.gemini/antigravity-cli/settings.json bleibt unverändert). Syntax: action(target),
# command(x) gilt als Präfix. "deny" gewinnt immer gegen "allow".
DELEGATE_ALLOW = [
    "command(mkdir)", "command(ls)", "command(cat)", "command(head)", "command(tail)",
    "command(grep)", "command(find)", "command(wc)", "command(pwd)",
    "command(git status)", "command(git diff)", "command(git log)", "command(git show)",
]
DELEGATE_ALLOW_TESTS = [  # nur mit AGY_BRIDGE_DELEGATE_ALLOW_TESTS=1 – läuft zusätzlich in der Sandbox
    "command(pytest)", "command(python -m pytest)", "command(python3 -m pytest)",
    "command(npm test)", "command(npm run test)",
]
DELEGATE_DENY = [
    "command(rm)", "command(sudo)", "command(curl)", "command(wget)", "command(ssh)", "command(scp)",
    "command(pip)", "command(pip3)", "command(npm install)", "command(npm i)", "command(brew)",
    "command(git push)", "command(git commit)", "command(git reset)", "command(git checkout)",
    "command(git switch)", "command(git branch)", "command(git worktree)",
]
# Arbeitskopien liegen bewusst AUSSERHALB des Benutzerordners (Temp-Ordner des Systems), damit
# das Schreiben im ganzen Benutzerordner gesperrt werden kann (siehe WRITE_DENY_ROOTS).
WORKTREE_DIR = Path(
    os.environ.get("AGY_BRIDGE_WORKTREE_DIR", str(Path(tempfile.gettempdir()) / "agy-bridge-worktrees"))
).expanduser().resolve()

# Schreib-Sperren für agy_delegate: "deny" hat bei agy immer Vorrang vor "allow".
# Erlaubt wird nur die jeweilige Arbeitskopie; der Benutzerordner und Programmordner sind gesperrt.
WRITE_TOOLS = ["write_file"]  # Name der Schreib-Berechtigung bei agy (Syntax: write_file(<pfad>))
WRITE_DENY_ROOTS = [
    p for p in (Path.home(), Path("/Applications"), Path("/Library"), Path("/opt"),
                Path("/usr/local"), Path("/etc"), Path("/System"))
    if p.exists()
]

# Wachposten: Dateien/Ordner im Benutzerordner, die ein Angreifer gern verändert (Autostart,
# Shell-Konfiguration, SSH). Ändern sie sich während eines agy-Laufs, schlägt die Bridge Alarm.
SENTINELS = [".zshrc", ".zprofile", ".zshenv", ".bashrc", ".bash_profile", ".profile",
             ".gitconfig", ".ssh", "Library/LaunchAgents", ".config/autostart"]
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
                        ("AGY_BRIDGE_FALLBACK_MODEL", FALLBACK_MODEL),
                        ("AGY_BRIDGE_DELEGATE_MODEL", DELEGATE_MODEL)):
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


_LAST_USAGE: dict = {}  # Token-Verbrauch des letzten agy-Aufrufs (für das Log)


def _call_agy(prompt: str, cwd: Path, model: str, mode: str = "plan",
              timeout: int = TIMEOUT, extra_args: list[str] | None = None) -> tuple[int, str | None, str, str]:
    """Ein einzelner agy-Aufruf. Gibt (returncode, response, extra_hinweis, stderr) zurück."""
    args = [
        AGY,
        "--print", prompt,
        "--output-format", "json",
        "--mode", mode,                         # Prinzip 2: "plan" = nur lesen (nur agy_delegate nutzt accept-edits)
        "--model", model,                       # Denkstufe steckt im Modellnamen
        "--print-timeout", f"{timeout - 30}s",  # agy soll vor unserer harten Grenze aufhören
        *(extra_args or []),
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
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        raise RuntimeError(f"agy ({model}) hat nach {timeout}s nicht geantwortet und wurde beendet.")

    response, extra, rc = None, "", proc.returncode
    try:
        data = json.loads(stdout)
        response = data.get("response")
        _LAST_USAGE.clear()
        if isinstance(data.get("usage"), dict):
            _LAST_USAGE.update({k: v for k, v in data["usage"].items() if isinstance(v, (int, float))})
        if isinstance(data.get("num_turns"), int):
            _LAST_USAGE["num_turns"] = data["num_turns"]
        extra += _plan_artifacts(data.get("conversation_id"))
        status = data.get("status")
        if status and status != "SUCCESS":
            rc = rc or 1  # agy meldet Misserfolg, auch wenn der Exit-Code 0 ist
            stderr = f"status={status}\n{stderr}"
        if data.get("finished_reason"):
            extra += f"\n\n[Hinweis: agy hat vorzeitig aufgehört – {data['finished_reason']}]"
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


def _home_state() -> dict:
    """Fingerabdruck sensibler Stellen im Benutzerordner (Existenz + Änderungszeit) und der
    Einträge direkt im Benutzerordner. Sehr schnell, liest keine Dateiinhalte."""
    home = Path.home()
    state: dict = {}
    for rel in SENTINELS:
        p = home / rel
        try:
            st = p.stat()
            state[rel] = (st.st_mtime_ns, st.st_size)
        except OSError:
            state[rel] = None
    try:
        state["<home-eintraege>"] = sorted(e.name for e in os.scandir(home))
    except OSError:
        pass
    return state


def _home_diff(before: dict, after: dict) -> list[str]:
    changes = []
    for key in sorted(set(before) | set(after)):
        if before.get(key) == after.get(key):
            continue
        if key == "<home-eintraege>":
            new = set(after.get(key, [])) - set(before.get(key, []))
            gone = set(before.get(key, [])) - set(after.get(key, []))
            changes += [f"neu im Benutzerordner: ~/{n}" for n in sorted(new)]
            changes += [f"verschwunden aus dem Benutzerordner: ~/{n}" for n in sorted(gone)]
        else:
            changes.append(f"verändert: ~/{key}")
    return changes


def _run_agy(prompt: str, cwd: Path, tool: str, thorough: bool = False, *, mode: str = "plan",
             guard_dir: Path | None = None, models: list[str] | None = None,
             timeout: int = TIMEOUT, extra_args: list[str] | None = None) -> str:
    if not AGY:
        raise RuntimeError("`agy` nicht gefunden. Ist die Antigravity CLI installiert und `agy` im PATH?")
    _check_config()

    prompt = _truncate(prompt, MAX_CHARS)
    if prompt.lstrip().startswith("/"):
        prompt = "Anfrage: " + prompt  # nie mit Slash-Befehl beginnen (Prinzip 3)
    guard_dir = guard_dir or cwd  # Wächter: dieser Ordner darf sich NICHT verändern
    before = _git_state(guard_dir)
    home_before = _home_state()
    if models is None:
        primary = MODEL_THOROUGH if thorough else MODEL
        models = [primary] + ([FALLBACK_MODEL] if FALLBACK_MODEL and FALLBACK_MODEL != primary else [])

    for i, model in enumerate(models):
        started = time.monotonic()
        _LAST_USAGE.clear()
        rc, response, extra, stderr = _call_agy(prompt, cwd, model, mode, timeout, extra_args)
        _log({
            "tool": tool, "cwd": str(cwd), "model": model, "thorough": thorough, "mode": mode,
            "prompt_chars": len(prompt), "prompt_start": prompt.replace(READ_ONLY_NOTE, "").strip()[:240],
            "returncode": rc, "seconds": round(time.monotonic() - started, 1),
            "usage": dict(_LAST_USAGE),
        })
        home_after = _home_state()
        home_changes = _home_diff(home_before, home_after)
        if home_changes:
            _log({"tool": tool, "WARNUNG": "Benutzerordner verändert", "details": home_changes[:20]})
            extra += ("\n\n🚨 SICHERHEITSWARNUNG DER BRIDGE: Während dieses Aufrufs hat sich im Benutzerordner "
                      "etwas verändert:\n" + "\n".join(f"- {c}" for c in home_changes[:20]) +
                      "\nDas kann ein anderes Programm gewesen sein, aber auch agy. Arbeite NICHT weiter, "
                      "bevor der Nutzer das geprüft hat, und melde es ihm sofort.")
            home_before = home_after
        after = _git_state(guard_dir)
        if before is not None and after != before:
            _log({"tool": tool, "cwd": str(guard_dir), "WARNUNG": "Arbeitsverzeichnis wurde verändert"})
            extra += ("\n\n⚠️ WARNUNG DER BRIDGE: Während dieses Aufrufs hat sich `git status` im Repo "
                      "verändert. agy hat möglicherweise Dateien geändert. Prüfe `git status` / `git diff`, "
                      "bevor du weiterarbeitest, und melde das dem Nutzer.")
            before = after
        if rc == 0 and response:
            used = f"[Antwort von {model}]\n\n"
            if i > 0:
                used = f"[Antwort von Reserve-Modell {model} – {models[0]} war nicht verfügbar]\n\n"
            return used + response + extra

        if "auto-denied" in stderr or "cannot prompt" in stderr:
            raise RuntimeError(
                f"agy ({model}) wollte etwas tun, das im Hintergrund nicht freigegeben ist, und hat abgebrochen.\n"
                "Das ist eine Schutzmassnahme, kein Absturz. Die Aufgabe ggf. so formulieren, dass agy nur "
                "Dateien bearbeitet und keine Befehle ausführt (Tests lässt Claude laufen).\n"
                f"--- Meldung von agy ---\n{_truncate(stderr.strip(), 1500)}"
            )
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
def agy_review_diff(directory: str, base: str = "main", focus: str = "", thorough: bool = False,
                    requirements: str = "") -> str:
    """Lässt Antigravity die Änderungen gegenüber einem Git-Branch reviewen.
    Die Bridge erzeugt den Diff selbst (git diff <base>) und schickt ihn an agy.

    directory: absoluter Pfad zum Git-Repo (muss freigegeben sein)
    base:      Vergleichs-Branch/Commit, z.B. "main" oder "HEAD~1"
    focus:     optional, worauf besonders geachtet werden soll (z.B. "Sicherheit")
    thorough:  true für heikle Änderungen (Auth, Datenbank, Zahlungen, grosse Umbauten)
    requirements: optional, absoluter Pfad zu einer Datei oder einem Ordner mit den Anforderungen
              (Aufgabenstellung, Spezifikation, Issue-Text). Dann liest Antigravity sie selbst und prüft
              zusätzlich, ob der Code das tut, was er soll. Teurer – für fertige Features/Abgaben.
    """
    cwd = _check_dir(directory)
    req = None
    if requirements:
        rp = Path(requirements).expanduser().resolve()
        _check_dir(str(rp if rp.is_dir() else rp.parent))
        if not rp.exists():
            raise ValueError(f"Anforderungen nicht gefunden: {rp}")
        req = rp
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
        "Du darfst andere Dateien im Repo lesen, wenn du Kontext brauchst (z.B. aufgerufene Funktionen), "
        "aber nur gezielt – nicht das ganze Repo durchgehen.\n"
        + (f"Besonderer Fokus: {focus}\n" if focus else "")
        + (
            "\nANFORDERUNGS-CHECK:\n"
            f"Die Anforderungen stehen in {req}. Lies sie selbst und prüfe unabhängig in einem eigenen Abschnitt "
            "'Anforderungen': (a) Was ist verlangt, aber nicht oder falsch umgesetzt? (b) Was wurde anders "
            "umgesetzt als verlangt? (c) Welche Randfälle aus den Anforderungen fehlen (auch in den Tests)? "
            "Nenne jeweils die Stelle in den Anforderungen und im Code. Was du nicht prüfen konntest, nenne ausdrücklich.\n"
            if req else ""
        )
        + "\n```diff\n" + diff.stdout + "\n```"
    )
    return _run_agy(prompt, cwd, "agy_review_diff", thorough)


TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".tex", ".rst", ".adoc", ".org", ".qmd", ".rmd"}
MAX_TEXT_CHARS = int(os.environ.get("AGY_BRIDGE_MAX_TEXT_CHARS", "60000"))


@mcp.tool()
def agy_review_text(file: str, focus: str = "", audience: str = "", thorough: bool = False,
                    materials: str = "") -> str:
    """Lässt Antigravity einen Text (Report, Kapitel, Essay, Folien-Skript) kritisch lesen
    und gibt Feedback – OHNE den Text umzuschreiben.

    file:     absoluter Pfad zu einer Textdatei (.md, .txt, .tex, …) in einem freigegebenen Ordner.
              Word/PDF vorher umwandeln, z.B.: pandoc bericht.docx -o bericht.md
    focus:    optional, z.B. "Argumentation in Kapitel 3" oder "roter Faden"
    audience: optional, z.B. "Dozierende ZHAW, Modul Business IT Strategy"
    thorough: true für wichtige Abgaben (Bachelorarbeit, benotete Reports)
    materials: optional, absoluter Pfad zu einem Ordner mit Unterlagen (Slides, Readings, Quellen-PDFs).
              Dann liest Antigravity diese Unterlagen SELBST und prüft unabhängig, ob der Inhalt des Textes
              damit übereinstimmt (Faktencheck). Teuer im agy-Kontingent – nur für Endfassungen sinnvoll.
    """
    path = Path(file).expanduser().resolve()
    mat_dir = None
    if materials:
        mat_dir = _check_dir(materials)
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
        + (
            "\nFAKTENCHECK GEGEN DIE UNTERLAGEN:\n"
            f"Im Ordner {mat_dir} liegen die Unterlagen (Slides, Readings, Quellen). Lies sie selbst und prüfe "
            "unabhängig, ob die inhaltlichen Aussagen, Zahlen, Zitate und Seitenangaben im Text mit den Unterlagen "
            "übereinstimmen. Liste in einem eigenen Abschnitt 'Faktencheck' auf: (a) Aussagen, die den Unterlagen "
            "widersprechen oder sie verzerren, (b) Zahlen/Seiten, die nicht stimmen, (c) wichtige Inhalte der "
            "Unterlagen, die im Text fehlen oder falsch gewichtet sind. Nenne jeweils die Stelle im Text und die "
            "Fundstelle in den Unterlagen (Datei + Seite/Folie). Was du nicht prüfen konntest, nenne ausdrücklich. "
            "Lies nur Dateien in diesem Ordner, keine Webseiten.\n"
            if mat_dir else ""
        )
        + f"\n--- TEXT: {path.name} ---\n{text}\n--- ENDE TEXT ---"
    )
    cwd = mat_dir if mat_dir else path.parent
    return _run_agy(prompt, cwd, "agy_review_text", thorough)


def _git(args: list[str], cwd: Path, timeout: int = 120) -> subprocess.CompletedProcess:
    git = shutil.which("git")
    if not git:
        raise RuntimeError("git nicht gefunden.")
    return subprocess.run(
        [git, *args], cwd=str(cwd), stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=timeout,
    )


@mcp.tool()
def agy_delegate(directory: str, task: str, base: str = "HEAD", thorough: bool = False) -> str:
    """Gibt eine klar umrissene Aufgabe (Fleissarbeit) an Antigravity ab, um Claude-Kontingent zu sparen:
    z.B. Tests schreiben, Docstrings ergänzen, einfache Umbauten, erste Entwürfe.

    Sicherheit: agy arbeitet NICHT in deinem Ordner, sondern in einer separaten Git-Kopie (Worktree)
    auf einem neuen Branch `agy/…`. Dein Arbeitsordner bleibt unverändert. Das Ergebnis kommt als
    Diff zurück – prüfe es und übernimm es nur, wenn es gut ist (z.B. `git merge <branch>`).

    directory: absoluter Pfad zu einem Git-Repo (muss freigegeben sein)
    task:      genaue Aufgabe inkl. welcher Dateien, z.B. "Schreibe pytest-Tests für calc.add in tests/test_calc.py"
    base:      von welchem Stand aus gearbeitet wird (Standard: aktueller Commit HEAD).
               Nicht committete Änderungen sind in der Kopie NICHT enthalten.
    thorough:  true = stärkeres Modell für anspruchsvollere Aufgaben
    """
    repo_dir = _check_dir(directory)
    top = _git(["rev-parse", "--show-toplevel"], repo_dir)
    if top.returncode != 0:
        raise ValueError(f"Kein Git-Repo: {repo_dir}. agy_delegate braucht Git (für die sichere Kopie).")
    repo = _check_dir(top.stdout.strip())
    if not REF_RE.match(base):
        raise ValueError(f"Ungültiger Git-Ref: {base!r}")
    base_sha = _git(["rev-parse", "--verify", f"{base}^{{commit}}"], repo)
    if base_sha.returncode != 0:
        raise ValueError(f"Git-Ref nicht gefunden: {base!r} (gibt es schon einen Commit?)")
    base_sha = base_sha.stdout.strip()

    for root in WRITE_DENY_ROOTS:
        if WORKTREE_DIR == root or WORKTREE_DIR.is_relative_to(root):
            raise RuntimeError(
                f"AGY_BRIDGE_WORKTREE_DIR ({WORKTREE_DIR}) liegt in einem gesperrten Bereich ({root}). "
                "Die Arbeitskopie muss ausserhalb liegen, z.B. im Temp-Ordner (Standard)."
            )
    dirty = bool(_git(["status", "--porcelain"], repo).stdout.strip())
    stamp = time.strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "-", task.lower())[:30].strip("-") or "aufgabe"
    branch = f"agy/{slug}-{stamp}"
    wt = WORKTREE_DIR / f"{re.sub(r'[^A-Za-z0-9._-]', '_', repo.name)}-{stamp}"
    WORKTREE_DIR.mkdir(parents=True, exist_ok=True)

    add = _git(["worktree", "add", "-b", branch, str(wt), base_sha], repo)
    if add.returncode != 0:
        raise RuntimeError(f"git worktree add fehlgeschlagen:\n{add.stderr.strip()}")

    prompt = (
        "Du arbeitest in einer separaten Kopie eines Git-Repos. Erledige genau diese Aufgabe:\n\n"
        f"{task}\n\n"
        "Regeln:\n"
        "- Ändere nur Dateien in diesem Ordner und nur, was für die Aufgabe nötig ist. Schreiben ausserhalb\n"
        "  dieses Ordners ist gesperrt und bricht den Lauf ab.\n"
        "- Arbeite mit deinen Datei-Werkzeugen (lesen, anlegen, bearbeiten). Führe KEINE Shell-Befehle aus –\n"
        "  ausser einfachen Lese-Befehlen (ls, cat, grep, find) und mkdir. Andere Befehle sind gesperrt und\n"
        "  würden den ganzen Lauf abbrechen. Tests NICHT selbst ausführen, das macht Claude danach.\n"
        "- Keine Secrets/.env anfassen, nichts herunterladen, keine Pakete installieren, nichts löschen,\n"
        "  was nicht zur Aufgabe gehört. Nicht committen – das übernimmt die Bridge.\n"
        "- Erfinde keine APIs: Lies den vorhandenen Code, bevor du ihn verwendest.\n"
        "- Antworte am Ende kurz: welche Dateien du geändert hast, was du NICHT testen konntest, offene Fragen."
    )
    models = [MODEL_THOROUGH] if thorough else [DELEGATE_MODEL]
    if FALLBACK_MODEL and FALLBACK_MODEL not in models:
        models.append(FALLBACK_MODEL)

    keep_branch = False
    try:
        allow = DELEGATE_ALLOW + (DELEGATE_ALLOW_TESTS if os.environ.get("AGY_BRIDGE_DELEGATE_ALLOW_TESTS") == "1" else [])
        allow += [f"{t}({wt})" for t in WRITE_TOOLS]                       # nur die Arbeitskopie
        deny = DELEGATE_DENY + [f"{t}({r})" for t in WRITE_TOOLS for r in WRITE_DENY_ROOTS]
        session_settings = json.dumps({"permissions": {"allow": allow, "deny": deny}})
        answer = _run_agy(prompt, wt, "agy_delegate", thorough, mode="accept-edits",
                          guard_dir=repo, models=models, timeout=DELEGATE_TIMEOUT,
                          extra_args=["--sandbox", "--settings", session_settings])
        _git(["add", "-A"], wt)
        _git(["-c", "user.name=Antigravity (agy)", "-c", "user.email=agy@localhost",
                       "commit", "-q", "--no-verify", "-m", f"agy: {task[:72]}"], wt)
        changed = _git(["rev-list", "--count", f"{base_sha}..{branch}"], repo).stdout.strip()
        if changed in ("", "0"):
            return answer + "\n\n---\n**Bridge:** agy hat in der Kopie keine Dateien geändert. Es bleibt kein Branch zurück."
        keep_branch = True
        stat = _git(["diff", "--stat", f"{base_sha}..{branch}"], repo).stdout.strip()
        diff = _git(["diff", f"{base_sha}..{branch}"], repo).stdout
    finally:
        _git(["worktree", "remove", "--force", str(wt)], repo)
        _git(["worktree", "prune"], repo)
        if not keep_branch:  # erst nach dem Entfernen der Kopie löschbar
            _git(["branch", "-D", branch], repo)

    note = ("\n⚠️ Achtung: Dein Arbeitsordner hatte nicht committete Änderungen – die sind in agys Kopie "
            "NICHT enthalten.\n" if dirty else "")
    return (
        f"{answer}\n\n---\n**Bridge:** agy hat auf dem Branch `{branch}` gearbeitet "
        f"(dein Arbeitsordner ist unverändert).{note}\n"
        f"```\n{stat}\n```\n"
        "Nächste Schritte (Claude: prüfe den Diff kritisch, bevor du etwas übernimmst):\n"
        f"- ansehen: `git diff {base_sha[:10]}..{branch}`\n"
        f"- übernehmen: `git merge {branch}` (oder einzelne Dateien: `git checkout {branch} -- <datei>`)\n"
        f"- verwerfen: `git branch -D {branch}`\n\n"
        f"```diff\n{_truncate(diff, 15000)}\n```"
    )


if __name__ == "__main__":
    if not ALLOWED_ROOTS:
        print("[agy-bridge] Warnung: AGY_BRIDGE_ALLOWED_ROOTS ist leer – alle Aufrufe werden abgelehnt.",
              file=sys.stderr)
    mcp.run()  # stdio-Transport
