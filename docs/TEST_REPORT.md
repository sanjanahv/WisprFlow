# Test report

Date: 28 November 2026 (IST)  
Environment: Windows, Python 3.11.9, Playwright Chromium; Docker unavailable on this test host.

## Batch 3 release candidate

| Check | Actual result |
|---|---|
| Consolidated regression: `python -m pytest -q` | 27 passed, 0 failed, 15 dependency deprecation warnings, 151.24 s |
| Targeted indexing/vision/app suite | 17 passed, 0 failed, 15 warnings, 600.11 s under concurrent model load |
| Browser smoke | 1440×900, 1280×720, and 390×844 layouts passed |
| Browser workflow | real prerecorded audio through MediaRecorder and local STT → results; preview; exact plan; confirmation; move; undo passed |
| Browser voice timing | 12.363 s including a 4 s recording; approximately 8.4 s recording-end to completed results on the final release run |
| Static checks | Python compile, JavaScript syntax, staged diff/secret checks are release gates |

Browser screenshots use only the generated synthetic workspace and are stored under `docs/screenshots/`.

## Retrieval and indexing evidence

The labeled 33-file multimodal fixture benchmark achieved 5/5 success@5 for English, Hindi, and Kannada photograph queries. Median query latency was 0.1996 s, p95 0.2146 s, unchanged incremental refresh 0.123 s, and cold full-corpus indexing 69.709 s.

A separate uncached image worker run took 376 s on this Windows CPU host. Profiling identified model startup plus CPU image/concept encoding inside the isolated CLIP worker as the bottleneck. Batch 3 keeps that process below normal priority on Windows, caps its compute threads, serializes workers, defers new workers while STT is active, records worker-stage timings, and lets searches read committed SQLite rows while indexing continues. The 376 s run was not repeated merely to produce a better-looking number.

## Voice evidence

Sarvam Saaras v4 remains optional and consent-gated; no API key was available, so no live Sarvam result is claimed. Faster Whisper remains the key-free local provider. Earlier clean-process warm runs measured 1.72–2.27 s speech-to-actionable result; sustained multimodal workloads measured 4.10–5.07 s. The final release browser run measured about 8.4 s after recording ended while other local model workloads were active. Warm sub-3-second performance is therefore not consistent on this host.

Typed Hindi, Kannada, Hinglish, and Kannada-English command parsing is covered by automated tests. Human-recorded Kannada and Kannada-English speech accuracy remains unverified. Synthetic Kannada speech was not acceptable and is not reported as a pass.

## Safety evidence

Verified behaviors include per-session synthetic roots, traversal and cross-origin rejection, opaque-filename content retrieval, exact immutable plans, stale-hash and collision refusal, confirmation idempotency, real filesystem move/undo, index relocation, local-only no-cloud selection, cloud consent enforcement, silence/uncertainty fail-closed handling, and incremental visual reuse.

## Unresolved release limitations

- Live Sarvam latency/accuracy requires a private `SARVAM_API_KEY` and explicit recording consent.
- Physical microphone testing on Chrome/Edge and consented human English/Hindi/Kannada/code-mixed recordings remain manual gates.
- Docker could not be run because Docker is unavailable on this host; CI Docker status must be checked after push.
- Uncached photograph embedding remains too slow for an interactive foreground operation on this CPU; it is isolated and deprioritized rather than misrepresented as solved.
