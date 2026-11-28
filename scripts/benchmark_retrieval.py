from __future__ import annotations

import json
import shutil
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.fixtures import generate_fixture_corpus
from app.indexing import Index
from app.intent import parse_intent


CASES = [
    ("notes about queries keys and values", {"sem_notes_13.docx"}),
    ("long document sparse self attention", {"rp_1049.pdf"}),
    ("encoder decoder positional encoding", {"rp_2931.pdf"}),
    ("survey of transformer models", {"rp_7710.pdf"}),
    ("electrical voltage coils and substations", {"electrical_88.pdf"}),
    ("quantum superposition entanglement", {"quantum_07.pdf"}),
    ("resume cover letter interview", {"x_220.docx"}),
    ("hostel accommodation bill", {"invoice_739.docx"}),
    ("flight ticket Bengaluru Delhi", {"img_4832.png"}),
    ("college tuition fee receipt", {"img_9127.png"}),
    ("restaurant dosa coffee bill", {"img_5520.png"}),
    ("graph message passing node classification", {"a91.txt"}),
    ("database transaction serializability", {"c44.txt"}),
    ("operating system virtual memory deadlock", {"d08.txt"}),
    ("compiler lexical analysis parsing", {"notes_18.txt"}),
    ("TCP routing congestion control", {"notes_27.txt"}),
    ("internet service invoice", {"bill_205.txt"}),
    ("Python API software internship", {"company_a.txt"}),
    ("मेरी बेंगलुरु से दिल्ली की फ्लाइट टिकट", {"img_4832.png"}),
    ("ಇಂಟರ್ನ್‌ಶಿಪ್ ರೆಸ್ಯೂಮ್ ಮತ್ತು ಸಂದರ್ಶನ ದಾಖಲೆಗಳು", {"x_220.docx", "company_a.txt", "company_b.txt"}),
]


def main() -> None:
    root = Path("data/benchmark-phase-a")
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    generate_fixture_corpus(root)
    index = Index(root)
    started = time.perf_counter()
    cold_stats = index.refresh()
    cold_seconds = time.perf_counter() - started
    started = time.perf_counter()
    warm_stats = index.refresh()
    incremental_seconds = time.perf_counter() - started

    latencies = []
    successes = 0
    details = []
    for query, expected in CASES:
        started = time.perf_counter()
        results = index.search(parse_intent(query).topic, limit=5)
        elapsed = time.perf_counter() - started
        latencies.append(elapsed)
        names = [result["name"] for result in results]
        passed = bool(expected & set(names))
        successes += int(passed)
        details.append({"query": query, "expected": sorted(expected), "top5": names, "passed": passed, "seconds": round(elapsed, 4)})

    ordered = sorted(latencies)
    report = {
        "files": index.status()["total"],
        "model": index.provider.model_id,
        "cold_index_seconds": round(cold_seconds, 3),
        "cold_stats": cold_stats,
        "incremental_seconds": round(incremental_seconds, 3),
        "incremental_stats": warm_stats,
        "queries": len(CASES),
        "success_at_5": round(successes / len(CASES), 4),
        "latency_p50_seconds": round(statistics.median(latencies), 4),
        "latency_p95_seconds": round(ordered[max(0, int(len(ordered) * 0.95) - 1)], 4),
        "details": details,
    }
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
