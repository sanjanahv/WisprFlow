---
title: FlowFiles
emoji: 🎙️
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 3000
pinned: false
---

# FlowFiles

FlowFiles is an independent, voice-first file organizer inspired by low-friction dictation interfaces. It searches document contents, screenshot OCR, metadata, and genuine photograph embeddings, proposes exact file operations, asks once for confirmation, and supports conflict-safe undo.

## Run locally

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 3000
```

Open <http://localhost:3000>. No `.env` or API key is required. The default workspace is isolated synthetic data; FlowFiles never accesses arbitrary computer folders.

### Run against one chosen folder with Docker

Use the folder compose profile for a self-contained local evaluation. It mounts only the folder you specify at `/workspace`, keeps a separate persistent index volume, binds the service to loopback, and requires a local token.

PowerShell:

```powershell
$env:FLOWFILES_FOLDER = 'C:\Users\you\Desktop\FlowFiles_Test'
$env:FLOWFILES_LOCAL_TOKEN = (python -c "import secrets; print(secrets.token_hex(24))")
docker compose -f docker-compose.folder.yml up --build -d
Start-Process "http://127.0.0.1:3000/?token=$env:FLOWFILES_LOCAL_TOKEN"
```

Create `FlowFiles_Test` yourself and place only files you want indexed inside it. The container runs in personal mode, uses that folder as its only authorized root, and stores its SQLite index in the named `flowfiles-folder-data` volume. Stop it with `docker compose -f docker-compose.folder.yml down`; add `-v` only if you intentionally want to discard that benchmark index. Do not put API keys in the compose file or commit them.

## Test a real desktop folder (Windows PowerShell)

To test personal files locally, create a dedicated folder first so the application has an explicit, bounded scope:

```powershell
mkdir "$HOME\Desktop\smalltest"
# Copy a few PDFs, DOCX/TXT files, screenshots and photographs into smalltest.
cd WisprFlow
python -m pip install -r requirements.txt
```

Create a local `.env` file (never commit it) with:

```env
FLOWFILES_MODE=personal
FLOWFILES_LOCAL_ROOT=C:\Users\YOUR_NAME\Desktop\smalltest
FLOWFILES_DATA=C:\Users\YOUR_NAME\Desktop\WisprFlow\data_personal
FLOWFILES_PERSONAL_PORT=3001
FLOWFILES_LOCAL_TOKEN=replace-with-a-random-token
FLOWFILES_STT_PROVIDER=auto
SARVAM_STT_MODE=codemix
# Optional; keep server-side only:
# SARVAM_API_KEY=your-key
```

Generate a token with `python -c "import secrets; print(secrets.token_hex(32))"`, then start from the repository directory:

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 3001
```

Open `http://127.0.0.1:3001/?token=YOUR_TOKEN`. The header must say **Personal workspace** and name the authorized folder. Only files inside `smalltest` are indexed; the server is loopback-only. Use `FLOWFILES_STT_PROVIDER=sarvam` for strict Sarvam-only testing, or `auto` to permit the local fallback. Never place `.env`, `data_*`, personal files, model caches or API keys in Git.

For stronger English, Hindi, Kannada, and code-mixed speech recognition, optionally set `SARVAM_API_KEY` and leave `FLOWFILES_STT_PROVIDER=auto`. FlowFiles will use Sarvam Saaras v4 and visibly report the active provider. Set `FLOWFILES_STT_PROVIDER=local` to remain fully offline, or `sarvam` to require Sarvam and fail explicitly instead of falling back. Never put the key in source control.

Cloud audio is sent only after the browser asks for consent. Declining keeps `auto` mode local; `local` mode never contacts Sarvam. `SARVAM_STT_MODE=codemix` is the default because it preserves English technical terms inside Hindi/Kannada commands; `transcribe`, `translit`, and `verbatim` remain configurable for measured comparisons.

Docker evaluators can use:

```bash
docker compose up --build -d
```

Then open <http://localhost:3000> and check `GET /api/health`.

## Android prototype

The repository also contains a native Android prototype under `android/`. It uses MediaStore and the Storage Access Framework, keeps its searchable index in on-device SQLite, and exposes a permission-controlled floating voice capsule that can retrieve and open indexed content across applications.

Build it with a local Android SDK and Gradle 9.6:

```bash
gradle -p android testDebugUnitTest assembleDebug
```

Basic indexing uses ML Kit image labels, local OCR and document extraction. Optional advanced photograph intelligence uses the official Apache-2.0 EmbeddingGemma LiteRT model only after an explicit 388 MB download prompt and SHA-256 verification. Embeddings are persisted incrementally while the phone is charging and idle; users can pause or disable advanced indexing. The model and personal media are never committed to this repository.

The Android APK currently uses Android's key-free speech recognizer. Sarvam STT/TTS remains available in the web implementation but is not yet integrated into Android. Native-script query normalization is tested, while real human Hindi/Kannada voice accuracy still requires physical-device validation.

## Try it

- “Find my notes about attention mechanisms.”
- “Move my transformer architecture papers into Transformer Research, but leave out surveys.”
- Confirm the displayed immutable plan, then use **Undo**.
- “Pichhle mahine ke flight ticket screenshots dikhao.”

Search uses SQLite FTS5 plus genuine multilingual MiniLM embeddings over extracted PDF, DOCX, TXT, and screenshot OCR content—not filenames or canned answers. The browser records real microphone audio. Local transcription uses `faster-whisper` when installed and a model is configured; otherwise the UI clearly reports voice as unavailable and keeps typed input usable.

Photographs use local CLIP image embeddings persisted in SQLite. English, Hindi, and Kannada visual queries are bridged through multilingual MiniLM to persisted CLIP concept vectors. The bundled opaque-name fixture photographs have build-time vectors keyed by SHA-256; newly added images are embedded by an isolated local worker so the heavy vision tower does not remain in the voice process.

## Safety and privacy

All paths come from server-owned file IDs inside a per-session managed workspace. Mutations use an expiring exact plan, reject traversal/collisions, verify file hashes before execution, journal changes, and never overwrite. Undo also verifies the moved file is unchanged. There is no delete or arbitrary-command endpoint.

## Tests

```bash
pytest -q
```

Known limitations: uncached CLIP indexing is CPU-heavy on the measured Windows host, so it runs in a lower-priority isolated worker while already indexed files remain searchable. Kannada typed intent and visual retrieval are covered, but human-recorded Kannada speech and live Sarvam accuracy still require consented recordings and an API key. Docker and live physical-microphone checks must be performed on hosts that provide them. FlowFiles is not an official Wispr product or integration.

## Interface

The floating voice bar is the primary control and exposes real listening, transcription, processing, confirmation, completion, cancellation, and error states. Results include numbered matches, safe previews, image thumbnails, a single exact mutation approval, and conflict-safe undo. The public demo is always labeled as synthetic; personal folders are never silently mounted or scanned.

![FlowFiles desktop search results](docs/screenshots/desktop-results.png)

## Architecture

The browser sends microphone audio to the same-origin FastAPI backend. Speech is transcribed by consent-gated Sarvam Saaras v4 or key-free Faster Whisper, then a deterministic multilingual intent layer produces a bounded command. Retrieval fuses SQLite FTS5, multilingual MiniLM embeddings, OCR, metadata and persisted CLIP image vectors. Mutations produce an immutable plan, verify hashes, move without overwrite, journal every item and support conflict-safe undo.

Heavy uncached visual inference runs in a short-lived, lower-priority worker. The UI reports indexing progress, and searches continue against already-committed SQLite rows so visual indexing does not hold the voice request path.

## Verified release evidence

- 27 automated tests passed with zero failures.
- Browser microphone, retrieval, preview, one-confirmation move and undo passed in Playwright Chromium.
- Layouts passed at 1440x900, 1280x720 and 390x844.
- Labeled photograph retrieval reached 5/5 success@5 across English, Hindi and Kannada queries; median indexed query latency was 0.1996 seconds.
- The final browser voice workflow took 12.363 seconds including a four-second recording under concurrent local model load. Earlier clean warm runs measured 1.72-2.27 seconds; sub-three-second latency is not claimed as consistent.

See [the full test report](docs/TEST_REPORT.md), [three-minute demo script](docs/DEMO_SCRIPT.md), [submission checklist](docs/SUBMISSION_CHECKLIST.md), and [pitch PDF](output/pdf/FlowFiles_Pitch.pdf).
