# Architecture

FlowFiles is one FastAPI service serving a same-origin browser interface and API. Each browser receives a high-entropy HttpOnly session cookie and a private managed workspace seeded only with synthetic data.

The command path is: microphone or typed transcript → deterministic intent allowlist → content extraction/ranking → exact immutable plan → one confirmation → filesystem executor → journaled undo. User or document text never becomes executable code or a filesystem path. Search is read-only and immediate; mutations are serialized per workspace.

The current retrieval provider is a deterministic Unicode TF-IDF cosine hybrid over extracted TXT content. It is deliberately reported as degraded compared with the target multilingual neural embedding provider. The speech adapter invokes local `faster-whisper` only when explicitly installed and configured; audio is held in a temporary file for one request and removed automatically.

The filesystem is authoritative. Plans bind relative paths to SHA-256 hashes and expire after five minutes. Confirmation rechecks every source, rejects collisions, and uses same-workspace renames without overwrite. Undo rechecks destination hashes and original-path availability.

## Trust boundaries

- Public/default mode can access only synthetic, per-session managed files.
- The browser never supplies an absolute server path.
- Same-origin checks protect state-changing routes; credentials are not accepted by the frontend.
- No delete, shell, unrestricted mount, or arbitrary command API exists.
- Docker runs as an unprivileged user and exposes only port 3000.
