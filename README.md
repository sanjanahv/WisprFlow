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

## Deploy a public demo on Railway

Railway is suitable for a **demo-mode** deployment. Deploy the repository as a Docker service; Railway will use the included `Dockerfile` and the `$PORT` environment variable.

1. Create a Railway project and deploy this GitHub repository.
2. Add a persistent volume mounted at `/data` (1 GB or more).
3. Set these variables in Railway—never commit them:

   ```text
   FLOWFILES_MODE=demo
   FLOWFILES_DATA=/data
   FLOWFILES_STT_PROVIDER=local
   SARVAM_STT_MODE=codemix
   ```

4. Wait for the `/api/health` check to pass, then open the generated HTTPS domain.

For a Sarvam demo, add `SARVAM_API_KEY` as a Railway secret and use `FLOWFILES_STT_PROVIDER=auto`; browser cloud-audio consent is still required. Do not deploy personal folders, mount a home directory, or expose a personal-mode token publicly. Railway instances are appropriate for sanitized demo fixtures; personal-file evaluation should remain loopback-only or run on a private machine.

The included `render.yaml` documents equivalent container settings for other Docker hosts. Railway, Render, and similar hosts may need at least 2 GB RAM for the full MiniLM/CLIP/Whisper stack.

## Try it

- “Find my notes about attention mechanisms.”
- “Show the Databricks certificate from HackCulture.”
- “Find my electricity bills, excluding hotel bills.”
- “Organize invoices by vendor and month, then rename them using invoice numbers.”
- “Undo the last operation.”

Read-only searches execute immediately. Mutations produce one consolidated preview and require confirmation. Missing or ambiguous attributes are never invented.

## Architecture

```mermaid
flowchart LR
    U[Voice or typed instruction] --> S[Consent-gated speech layer]
    S --> I[Intent + constraints]
    U --> I
    I --> R[Hybrid retrieval]
    R --> F[SQLite FTS5]
    R --> M[Multilingual MiniLM]
    R --> O[OCR + metadata]
    R --> V[CLIP visual vectors]
    F --> K[Ranked candidates]
    M --> K
    O --> K
    V --> K
    K --> Q{Read-only or mutation?}
    Q -->|Search| P[Preview and open]
    Q -->|Organize| C[One confirmation]
    C --> X[Hash-checked file operation]
    X --> J[Persistent journal]
    J --> Z[Undo]
```

### What happens after you speak

1. The browser captures real microphone audio only after permission and cloud-consent checks.
2. Saaras v4 transcribes multilingual or code-mixed speech; local Faster-Whisper remains available without an API key.
3. The intent layer extracts the action, topic, dates, exclusions, file types, destination, and uncertainty.
4. Retrieval fuses OCR, FTS5, MiniLM semantics, metadata, and CLIP image similarity. Opaque filenames do not prevent content search.
5. A read-only request opens results immediately. A mutation becomes a visible, bounded plan and waits for one confirmation.
6. Every applied move is journaled and can be undone after hash verification.

Indexing is incremental. Text and image vectors persist in SQLite, while heavy visual inference is isolated from the voice request path. The UI reports real indexing coverage, confidence, latency, and active speech provider.

### Repository map

| Path | Purpose |
| --- | --- |
| `app/` | FastAPI backend, indexing, retrieval, voice, organization, and safety checks |
| `app/static/` | Floating voice bar, result previews, progress, and responsive UI |
| `tests/` | Retrieval, multilingual intent, organization, vision, and voice tests |
| `scripts/` | Benchmarks, browser smoke checks, fixture/model utilities |
| `docker-compose.yml` | Key-free demo container |
| `docker-compose.folder.yml` | Explicit one-folder personal evaluation |
| `docs/` | Public architecture, privacy, demo, and test evidence |

The current public product is the desktop/web application. Android experiments are intentionally outside this release surface.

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

## Hackathon runtime checklist

- `docker-compose.yml` starts the app with one command and maps host port `3000` to the application port.
- The container opens the FlowFiles interface, not a default server page; `/api/health` is used for readiness.
- Demo startup does not require `.env`, API keys, or cloud credentials. Missing Sarvam configuration is handled as an unavailable optional provider.
- `.env.example` documents every supported variable with placeholders only.
- The image runs as a non-root `flowfiles` user and stores runtime state in `/data`.
- The public repository contains source, tests, Docker configuration, synthetic fixtures, and sanitized assets—not personal files, model weights, caches, credentials, or private engineering instructions.

To smoke-test the container locally:

```bash
docker compose up --build -d
curl http://127.0.0.1:3000/api/health
docker compose down
```

## Status

FlowFiles is a hackathon prototype under active evaluation. Known limitations include CPU-heavy uncached visual indexing, provider/network variability for Sarvam, and the need for human-recorded multilingual voice validation on the target machine.
