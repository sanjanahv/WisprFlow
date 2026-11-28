"""Measure cold/warm local audio -> transcript -> actionable result by stage."""
from __future__ import annotations

import json
import os
import argparse
import time
from pathlib import Path

from fastapi.testclient import TestClient

os.environ["FLOWFILES_STT_PROVIDER"] = "local"

from app.main import app  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--prewarm", action="store_true")
args = parser.parse_args()


def run(client: TestClient, audio: Path) -> dict:
    total = time.perf_counter()
    with audio.open("rb") as stream:
        response = client.post("/api/voice/transcribe", files={"audio": (audio.name, stream, "audio/mpeg")})
    response.raise_for_status()
    transcript = response.json()
    command_started = time.perf_counter()
    command_response = client.post("/api/commands", json={"text": transcript["text"]})
    command_response.raise_for_status()
    command = command_response.json()
    return {
        "audio": audio.name,
        "transcript": transcript["text"],
        "provider": transcript["provider"],
        "voice": transcript["timing"],
        "command": command.get("timing", {}),
        "command_http_seconds": round(time.perf_counter() - command_started, 4),
        "end_to_end_seconds": round(time.perf_counter() - total, 4),
        "result_type": command["type"],
    }


with TestClient(app) as client:
    readiness = None
    if args.prewarm:
        warm_started = time.perf_counter()
        while True:
            readiness = client.get("/api/capabilities").json()
            if readiness["local_model_state"] in {"ready", "error"} and readiness["index_model_state"] in {"ready", "error"}:
                break
            if time.perf_counter() - warm_started > 120:
                raise TimeoutError("warm-up did not complete")
            time.sleep(0.2)
        readiness["observed_warmup_seconds"] = round(time.perf_counter() - warm_started, 3)
    rows = [run(client, Path("data/audio/english_find.mp3")) for _ in range(3)]
print(json.dumps({"mode": "local", "prewarmed": args.prewarm, "readiness": readiness, "rows": rows}, indent=2, ensure_ascii=False))
