# Test report

Date: 28 November 2026 (IST)  
Environment: Windows, Python 3.11.9; Docker unavailable on the test host.

## Executed

| Command | Result |
|---|---|
| `python -m pytest -q` | 11 passed, dependency deprecation warnings |
| `python -m compileall -q app tests` | passed |
| Local Uvicorn + `curl.exe /api/health` | HTTP 200, `status=ok` |
| Local Uvicorn + `curl.exe /` | HTTP 200, FlowFiles HTML |

Verified behaviors include opaque-filename content search, exact plan/confirmation/cancellation, real filesystem move and undo, session isolation, stale-hash refusal, traversal refusal, same-origin enforcement, and safe relative-path ZIP export.

## Targets versus evidence

Phase A real-provider benchmark on 30 generated files: 20 labeled queries, success@5 19/20 (95%); warm retrieval p50 0.0524 s and p95 0.0751 s; cold extraction/OCR/embedding index 43.217 s; unchanged incremental refresh 0.104 s. The English and Hindi cases passed; the Kannada internship case failed and remains an explicit Phase B issue. General photo semantics, real multilingual speech, live microphone browser QA, 500-file latency, manual time comparison, responsive screenshots, clean Docker build, and hosted HTTPS smoke are not yet measured.
