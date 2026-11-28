# FlowFiles

FlowFiles is an independent, voice-first file organizer inspired by low-friction dictation interfaces. It searches the *contents* of managed sample files, proposes exact file operations, asks once for confirmation, and supports conflict-safe undo.

## Run locally

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 3000
```

Open <http://localhost:3000>. No `.env` or API key is required. The default workspace is isolated synthetic data; FlowFiles never accesses arbitrary computer folders.

For stronger English, Hindi, Kannada, and code-mixed speech recognition, optionally set `SARVAM_API_KEY` and leave `FLOWFILES_STT_PROVIDER=auto`. FlowFiles will use Sarvam Saaras v4 and visibly report the active provider. Set `FLOWFILES_STT_PROVIDER=local` to remain fully offline, or `sarvam` to require Sarvam and fail explicitly instead of falling back. Never put the key in source control.

Cloud audio is sent only after the browser asks for consent. Declining keeps `auto` mode local; `local` mode never contacts Sarvam. `SARVAM_STT_MODE=codemix` is the default because it preserves English technical terms inside Hindi/Kannada commands; `transcribe`, `translit`, and `verbatim` remain configurable for measured comparisons.

Docker evaluators can use:

```bash
docker compose up --build -d
```

Then open <http://localhost:3000> and check `GET /api/health`.

## Try it

- “Find my notes about attention mechanisms.”
- “Move my transformer architecture papers into Transformer Research, but leave out surveys.”
- Confirm the displayed immutable plan, then use **Undo**.
- “Pichhle mahine ke flight ticket screenshots dikhao.”

Search uses SQLite FTS5 plus genuine multilingual MiniLM embeddings over extracted PDF, DOCX, TXT, and screenshot OCR content—not filenames or canned answers. The browser records real microphone audio. Local transcription uses `faster-whisper` when installed and a model is configured; otherwise the UI clearly reports voice as unavailable and keeps typed input usable.

## Safety and privacy

All paths come from server-owned file IDs inside a per-session managed workspace. Mutations use an expiring exact plan, reject traversal/collisions, verify file hashes before execution, journal changes, and never overwrite. Undo also verifies the moved file is unchanged. There is no delete or arbitrary-command endpoint.

## Tests

```bash
pytest -q
```

Known limitations: the photo path has metadata/OCR but no visual object encoder, Kannada retrieval needs improvement, and local Whisper remains the next phase. Docker and live microphone checks must be performed on a host that provides them. FlowFiles is not an official Wispr product or integration.
