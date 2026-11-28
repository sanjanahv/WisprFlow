from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.intent import parse_intent
from app.voice import WHISPER


EXPECTED = {
    "english_find.mp3": "search",
    "english_move.mp3": "move",
    "english_undo.mp3": "undo",
    "english_yes.mp3": "confirm",
    "hindi_ticket.mp3": "search",
    "kannada_internship.mp3": "search",
}


def main() -> None:
    rows = []
    for filename, expected_action in EXPECTED.items():
        path = Path("data/audio") / filename
        result = WHISPER.transcribe(path)
        intent = parse_intent(result["text"])
        rows.append({
            "file": filename,
            "transcript": result["text"],
            "detected_language": result["language"],
            "transcription_seconds": result["transcription_seconds"],
            "expected_action": expected_action,
            "actual_action": intent.action,
            "passed_action": intent.action == expected_action,
        })
    timings = [row["transcription_seconds"] for row in rows]
    report = {
        "model": WHISPER.model_name,
        "cases": len(rows),
        "action_accuracy": sum(row["passed_action"] for row in rows) / len(rows),
        "warm_median_seconds": statistics.median(timings[1:]),
        "rows": rows,
        "known_gap": "Kannada transcription quality is not acceptable on this synthetic voice fixture even when action defaults to search.",
    }
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
