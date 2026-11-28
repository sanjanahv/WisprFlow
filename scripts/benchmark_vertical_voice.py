from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

import app.main as main


def audio_command(client: TestClient, filename: str) -> tuple[dict, dict, float]:
    path = Path("data/audio") / filename
    started = time.perf_counter()
    with path.open("rb") as stream:
        transcript = client.post("/api/voice/transcribe", files={"audio": (path.name, stream, "audio/mpeg")}).json()
    result = client.post("/api/commands", json={"text": transcript["text"]}).json()
    return transcript, result, time.perf_counter() - started


def main_run() -> None:
    root = Path("data/vertical-voice")
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    main.BASE = root.resolve()
    main.SESSIONS.clear()
    rows = []
    with TestClient(main.app) as client:
        before = {item["id"] for item in client.get("/api/files").json()["files"]}
        transcript, plan, elapsed = audio_command(client, "english_move.mp3")
        rows.append({"stage": "spoken_move_to_plan", "transcript": transcript["text"], "type": plan.get("type"), "seconds": round(elapsed, 3), "count": len(plan.get("files", []))})
        transcript, completed, elapsed = audio_command(client, "english_yes.mp3")
        after = {item["id"] for item in client.get("/api/files").json()["files"]}
        rows.append({"stage": "spoken_confirm_to_execution", "transcript": transcript["text"], "type": completed.get("type"), "seconds": round(elapsed, 3), "paths_changed": before != after})
        transcript, undone, elapsed = audio_command(client, "english_undo.mp3")
        restored = {item["id"] for item in client.get("/api/files").json()["files"]}
        rows.append({"stage": "spoken_undo", "transcript": transcript["text"], "type": undone.get("type"), "seconds": round(elapsed, 3), "fully_restored": before == restored})
    print(json.dumps({"provider": "faster-whisper-base + multilingual-MiniLM + SQLite FTS5", "rows": rows, "passed": all(row["type"] in {"plan", "completed"} for row in rows) and rows[1]["paths_changed"] and rows[2]["fully_restored"]}, indent=2))


if __name__ == "__main__":
    main_run()
