# FlowFiles

**A voice-first file agent for the files you already own.**

FlowFiles turns a natural instruction into a bounded workflow: listen, understand, find the right content, preview the result, and—only after one explicit confirmation—organize it. It is a local-first hackathon prototype for documents, screenshots, photographs, and small-business records.

> FlowFiles is an independent prototype inspired by low-friction voice utilities. It is not an official Wispr product.

## Why it is different

- **Content, not filenames:** PDF/DOCX/TXT extraction, OCR, FTS5, multilingual MiniLM embeddings, metadata, and persisted CLIP image vectors are fused for ranking.
- **Voice with a safety boundary:** Sarvam Saaras v4 is consent-gated; Faster-Whisper is the offline fallback. The active provider is reported instead of hidden.
- **One confirmation for changes:** organization plans show exact paths, collision handling, hashes, and undo before anything moves.
- **Local-first privacy:** loopback-only personal mode, one authorized folder, server-side credentials, and incremental SQLite indexing.

## Run locally

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 3000
```

Open <http://127.0.0.1:3000>. With no configuration, FlowFiles uses an isolated demo workspace. Typed search requires no API key.

### Test one real folder (Windows PowerShell)

```powershell
mkdir "$HOME\Desktop\FlowFiles_Test"
cd C:\path\to\WisprFlow
python -m pip install -r requirements.txt
```

Create a local `.env` (never commit it):

```env
FLOWFILES_MODE=personal
FLOWFILES_LOCAL_ROOT=C:\Users\YOUR_NAME\Desktop\FlowFiles_Test
FLOWFILES_DATA=C:\path\to\WisprFlow\data_personal
FLOWFILES_LOCAL_TOKEN=replace-with-a-random-token
FLOWFILES_STT_PROVIDER=auto
SARVAM_STT_MODE=codemix
# Optional, server-side only:
# SARVAM_API_KEY=your-key
```

Start and open `http://127.0.0.1:3001/?token=YOUR_TOKEN`:

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 3001
```

Speech modes: `local` is offline-only; `sarvam` requires Saaras; `auto` tries Sarvam after browser consent and exposes an explicit local fallback. Credentials stay in `.env` on the server—never in frontend code, an APK, Docker, logs, or Git.

## Docker: one command, one folder

```powershell
$env:FLOWFILES_FOLDER = 'C:\Users\you\Desktop\FlowFiles_Test'
$env:FLOWFILES_LOCAL_TOKEN = (python -c "import secrets; print(secrets.token_hex(24))")
docker compose -f docker-compose.folder.yml up --build -d
Start-Process "http://127.0.0.1:3000/?token=$env:FLOWFILES_LOCAL_TOKEN"
```

Only the selected folder is mounted. The service binds to loopback and persists its SQLite index in a named volume. Stop it with `docker compose -f docker-compose.folder.yml down`.

## Try it

- “Find my notes about attention mechanisms.”
- “Show the Databricks certificate from HackCulture.”
- “Find my electricity bills, excluding hotel bills.”
- “Organize invoices by vendor and month, then rename them using invoice numbers.”
- “Undo the last operation.”

Read-only searches execute immediately. Mutations produce one consolidated preview and require confirmation. Missing or ambiguous attributes are never invented.

## Architecture

```text
microphone / typed command
        ↓
Sarvam Saaras or local STT → bounded intent + constraints
        ↓
FTS5 + OCR + MiniLM + metadata + CLIP hybrid retrieval
        ↓
results or organization plan → confirmation → journaled operation → undo
```

Indexing is incremental. Text and image vectors persist in SQLite, while heavy visual inference is isolated from the voice request path. The UI reports real indexing coverage and active speech provider.

## Android prototype

`android/` contains the permission-controlled native prototype using MediaStore/Storage Access Framework, on-device SQLite, and a floating voice capsule:

```bash
gradle -p android testDebugUnitTest assembleDebug
```

The web application is the complete evaluation surface today. Android screen-understanding and accessibility experiments remain permission-controlled research functionality.

## Privacy and safety

- Loopback-only by default; no public tunnel required.
- Personal mode accepts one explicitly authorized root.
- Traversal is rejected; mutations are hash-checked, collision-safe, journaled, and undoable.
- No automatic deletion or arbitrary command execution.
- Cloud audio is sent only after consent; local mode never contacts external STT.
- `.env`, databases, personal media, model weights, caches, and private toolkit files are excluded from Git.

## Verification

```bash
pytest -q
python scripts/benchmark_retrieval.py
python scripts/benchmark_voice.py
python scripts/browser_smoke.py
```

The repository contains synthetic fixtures and sanitized test assets only. See [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md), [`docs/PRIVACY.md`](docs/PRIVACY.md), and [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md).

## Status

FlowFiles is a hackathon prototype under active evaluation. Known limitations include CPU-heavy uncached visual indexing, provider/network variability for Sarvam, and the need for human-recorded multilingual voice validation on the target machine.
