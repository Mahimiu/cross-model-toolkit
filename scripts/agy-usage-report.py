#!/usr/bin/env python3
"""Zeigt, wofür agy über die Bridge wie viel verbraucht hat.

    python3 scripts/agy-usage-report.py          # heute
    python3 scripts/agy-usage-report.py 2026-12-17
"""
import json, sys, time
from collections import defaultdict
from pathlib import Path
import os

log = Path(os.environ.get("AGY_BRIDGE_LOG", Path.home() / ".agy-bridge" / "calls.log")).expanduser()
day = sys.argv[1] if len(sys.argv) > 1 else time.strftime("%Y-%m-%d")
rows = []
for line in log.read_text(encoding="utf-8", errors="replace").splitlines() if log.exists() else []:
    try:
        e = json.loads(line)
    except ValueError:
        continue
    if str(e.get("ts", "")).startswith(day) and "returncode" in e:
        rows.append(e)
if not rows:
    sys.exit(f"Keine agy-Aufrufe am {day} in {log}")

by = defaultdict(lambda: {"n": 0, "fail": 0, "sec": 0.0, "tok": 0, "turns": 0, "chars": 0})
for e in rows:
    k = (e.get("tool", "?"), e.get("model", "?"))
    u = e.get("usage") or {}
    b = by[k]
    b["n"] += 1; b["fail"] += e.get("returncode") != 0; b["sec"] += e.get("seconds", 0) or 0
    b["tok"] += u.get("total_tokens", 0) or 0; b["turns"] += u.get("num_turns", 0) or 0
    b["chars"] += e.get("prompt_chars", 0) or 0
print(f"agy-Aufrufe am {day}: {len(rows)}\n")
print(f"{'Tool':18} {'Modell':22} {'Aufrufe':>7} {'Fehler':>6} {'Minuten':>7} {'Tokens':>10} {'Prompt-Zeichen':>14}")
for (tool, model), b in sorted(by.items(), key=lambda x: -x[1]["tok"] or -x[1]["sec"]):
    print(f"{tool:18} {model:22} {b['n']:7} {b['fail']:6} {b['sec']/60:7.1f} {b['tok'] or '–':>10} {b['chars']:14}")
print("\nTokens werden erst seit dem Update vom 17.12. mitgeloggt (vorher '–').")
