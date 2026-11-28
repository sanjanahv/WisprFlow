"""Reproducible benchmark for human recordings; never generates or fabricates audio.

Place recordings in a private directory and create manifest.json:
[{"file":"en/find.wav","language":"en","expected_action":"search","terms":["attention"]}]
Run once per provider, e.g. FLOWFILES_STT_PROVIDER=local python scripts/benchmark_human_voice.py C:\private\voice-benchmark
For Sarvam also set SARVAM_API_KEY and pass --cloud-consent.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from app.intent import parse_intent
from app.voice import SPEECH

parser = argparse.ArgumentParser()
parser.add_argument("corpus", type=Path)
parser.add_argument("--cloud-consent", action="store_true")
args = parser.parse_args()
cases = json.loads((args.corpus / "manifest.json").read_text(encoding="utf-8"))
rows = []
for case in cases:
    path = (args.corpus / case["file"]).resolve()
    started = time.perf_counter()
    result = SPEECH.transcribe(path, allow_cloud=args.cloud_consent)
    intent = parse_intent(result["text"])
    text = result["text"].casefold()
    terms_ok = all(term.casefold() in text for term in case.get("terms", []))
    passed = intent.action == case["expected_action"] and terms_ok
    rows.append({"file": case["file"], "language": case["language"], "provider": result["provider"], "model": result["model"], "transcript": result["text"], "action": intent.action, "terms_ok": terms_ok, "seconds": round(time.perf_counter() - started, 3), "passed": passed})
print(json.dumps({"cases": len(rows), "passed": sum(row["passed"] for row in rows), "rows": rows}, indent=2, ensure_ascii=False))
