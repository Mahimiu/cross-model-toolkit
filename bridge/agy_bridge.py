# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.2,<2"]
# ///
"""
agy_bridge.py – eine minimale, selbst geschriebene MCP-Bridge
Claude Code  ->  Antigravity CLI (agy)

Ziel: so wenig Code, dass du alles selbst lesen kannst (~200 Zeilen).

Sicherheitsprinzipien
  1. Nur Ordner unter AGY_BRIDGE_ALLOWED_ROOTS sind erlaubt (ohne Einstellung: alles verboten).
  2. agy wird NIE mit --dangerously-skip-permissions gestartet.
  3. Kein shell=True – Argumente gehen als Liste an agy, keine Shell-Injection möglich.
  4. agy bekommt kein stdin (sonst würde es den MCP-Datenstrom von Claude "stehlen").
  5. Harte Zeitgrenze; bei Timeout wird der ganze Prozessbaum beendet.
  6. Jeder Aufruf wird in ~/.agy-bridge/calls.log protokolliert (ohne kompletten Prompt).
  7. Keine Netzwerk-Anfragen, keine Downloads – die Bridge ruft nur `agy` und `git diff` auf.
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

IS_WINDOWS = os.name == "nt"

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


def _run_agy(prompt: str, cwd: Path, tool: str) -> str:
    if not AGY:
        raise RuntimeError("`agy` nicht gefunden. Ist Antigravity installiert und `agy` im PATH?")

    prompt = _truncate(prompt, MAX_CHARS)
    args = [
        AGY,
        "--print", prompt,
        "--output-format", "json",              # braucht agy >= 1.1.8
        "--print-timeout", f"{TIMEOUT - 30}s",  # agy soll vor unserer harten Grenze aufhören
    ]

    popen_kwargs: dict = dict(
        cwd=str(cwd),
        stdin=subprocess.DEVNULL,   # Prinzip 4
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

    started = time.monotonic()
    proc = subprocess.Popen(args, **popen_kwargs)  # Prinzip 3: Liste, kein shell=True
    try:
        stdout, stderr = proc.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        _log({"tool": tool, "cwd": str(cwd), "result": "timeout"})
        raise RuntimeError(f"agy hat nach {TIMEOUT}s nicht geantwortet und wurde beendet.")

    duration = round(time.monotonic() - started, 1)
    response, extra = None, ""
    try:
        data = json.loads(stdout)
        response = data.get("response")
        if data.get("finished_reason"):
            extra = f"\n\n[Hinweis: agy hat vorzeitig aufgehört – {data['finished_reason']}]"
    except (json.JSONDecodeError, AttributeError):
        response = stdout.strip() or None  # Fallback: Rohtext

    _log({
        "tool": tool,
        "cwd": str(cwd),
        "prompt_chars": len(prompt),
        "prompt_start": prompt[:120],
        "returncode": proc.returncode,
        "seconds": duration,
    })

    if proc.returncode != 0 or not response:
        raise RuntimeError(
            f"agy returncode={proc.returncode}\n"
            f"{_truncate(response or '', 4000)}\n--- stderr ---\n{_truncate(stderr, 2000)}"
        )
    return response + extra


# ---------------------------------------------------------------- MCP-Tools
@mcp.tool()
def agy_ask(question: str, directory: str) -> str:
    """Stellt Antigravity (Gemini) eine Frage zu einem Projekt und gibt die Antwort zurück.
    Nur lesend gedacht – für Zweitmeinungen, Erklärungen, Architekturfragen.

    question:  die Frage an Antigravity
    directory: absoluter Pfad zum Projektordner (muss freigegeben sein)
    """
    cwd = _check_dir(directory)
    return _run_agy(f"{READ_ONLY_NOTE}\n\n{question}", cwd, "agy_ask")


@mcp.tool()
def agy_review_diff(directory: str, base: str = "main", focus: str = "") -> str:
    """Lässt Antigravity die Änderungen gegenüber einem Git-Branch reviewen.
    Die Bridge erzeugt den Diff selbst (git diff <base>) und schickt ihn an agy.

    directory: absoluter Pfad zum Git-Repo (muss freigegeben sein)
    base:      Vergleichs-Branch/Commit, z.B. "main" oder "HEAD~1"
    focus:     optional, worauf besonders geachtet werden soll (z.B. "Sicherheit")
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
    return _run_agy(prompt, cwd, "agy_review_diff")


if __name__ == "__main__":
    if not ALLOWED_ROOTS:
        print("[agy-bridge] Warnung: AGY_BRIDGE_ALLOWED_ROOTS ist leer – alle Aufrufe werden abgelehnt.",
              file=sys.stderr)
    mcp.run()  # stdio-Transport
