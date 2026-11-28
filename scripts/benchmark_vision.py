from __future__ import annotations

import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

import psutil

sys.stdout.reconfigure(encoding="utf-8")

from app.fixtures import generate_fixture_corpus
from app.indexing import Index, MultilingualMiniLM
from app.vision import VisualCLIP


CASES = [
    ("red bicycle beside a stone wall and plant", "p_7f21.png", "en"),
    ("mountain lake at sunrise with a yellow camping tent", "p_a913.png", "en"),
    ("blue coffee mug and oranges on a kitchen table", "p_c204.png", "en"),
    ("पत्थर की दीवार के पास लाल साइकिल", "p_7f21.png", "hi"),
    ("ಹಿಮ ಪರ್ವತದ ಸರೋವರದ ಬಳಿ ಹಳದಿ ಟೆಂಟ್", "p_a913.png", "kn"),
]


process = psutil.Process()
rss_before = process.memory_info().rss
with tempfile.TemporaryDirectory(prefix="flowfiles-vision-") as directory:
    root = Path(directory)
    generate_fixture_corpus(root)
    language = MultilingualMiniLM()
    index = Index(root, language, VisualCLIP(language))
    cold_started = time.perf_counter()
    cold_stats = index.refresh()
    cold_seconds = time.perf_counter() - cold_started
    rss_indexed = process.memory_info().rss
    incremental_started = time.perf_counter()
    incremental_stats = index.refresh()
    incremental_seconds = time.perf_counter() - incremental_started
    rows, latencies = [], []
    for query, expected, language_code in CASES:
        started = time.perf_counter()
        results = index.search(query, limit=5)
        elapsed = time.perf_counter() - started
        latencies.append(elapsed)
        names = [row["name"] for row in results]
        rows.append({"query": query, "language": language_code, "expected": expected, "top_5": names, "rank": names.index(expected) + 1 if expected in names else None, "seconds": round(elapsed, 4)})
    status = index.status()

ordered = sorted(latencies)
report = {
    "model": "sentence-transformers/clip-ViT-B-32 + multilingual MiniLM concept bridge",
    "files": status["total"], "visuals": status["visuals"],
    "cold_index_seconds": round(cold_seconds, 3), "cold_stats": cold_stats,
    "incremental_seconds": round(incremental_seconds, 3), "incremental_stats": incremental_stats,
    "query_median_seconds": round(statistics.median(latencies), 4),
    "query_p95_seconds": round(ordered[max(0, int(len(ordered) * 0.95) - 1)], 4),
    "rss_increase_mb": round((rss_indexed - rss_before) / 1024 / 1024, 1),
    "success_at_5": sum(row["rank"] is not None for row in rows) / len(rows),
    "rows": rows,
}
print(json.dumps(report, indent=2, ensure_ascii=False))
