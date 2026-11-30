from __future__ import annotations

import hashlib
import math
import os
import re
import secrets
import shutil
import sys
import threading
import time
import io
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from fastapi import Cookie, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.indexing import Index, MultilingualMiniLM, sha256 as indexed_hash
from app.fixtures import generate_fixture_corpus
from app.intent import parse_intent
from app.voice import SPEECH, BULBUL, TranscriptionError
from app.runtime import VOICE_ACTIVE
from app.vision import VisualCLIP
from app.organization import extract_evidence, safe_name

# Load local configuration without adding a dependency. Existing process
# environment variables always win; secrets remain server-side and are never
# returned to the browser.
def load_local_env() -> None:
    env_file = Path(__file__).parents[1] / ".env"
    if not env_file.is_file():
        return
    try:
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        return


if "pytest" not in sys.modules:
    load_local_env()
BASE = Path(os.getenv("FLOWFILES_DATA", Path(__file__).parents[1] / "data")).resolve()
STATIC = Path(__file__).parent / "static"
SESSION_RE = re.compile(r"^[a-f0-9]{32}$")
WORD_RE = re.compile(r"[\w\u0900-\u097f\u0c80-\u0cff]+", re.UNICODE)
STOP = {"the", "my", "a", "an", "all", "into", "folder", "please", "ke", "ka", "ki", "my", "find", "show", "move"}


@dataclass
class Plan:
    id: str
    files: list[str]
    destination: str
    hashes: dict[str, str]
    expires: float
    status: str = "pending"
    targets: dict[str, str] = field(default_factory=dict)


@dataclass
class Operation:
    id: str
    moves: list[tuple[str, str, str]]
    status: str = "applied"


@dataclass
class SessionState:
    root: Path
    index: Index | None = None
    plans: dict[str, Plan] = field(default_factory=dict)
    operations: dict[str, Operation] = field(default_factory=dict)
    last_results: list[str] = field(default_factory=list)
    pending_plan_id: str | None = None
    last_mutation_text: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)
    index_warmup_state: str = "idle"
    index_warmup_seconds: float | None = None


SESSIONS: dict[str, SessionState] = {}
GLOBAL_LOCK = threading.Lock()
SHARED_EMBEDDINGS = MultilingualMiniLM()
PROVIDER_FACTORY = lambda: SHARED_EMBEDDINGS
SHARED_VISION = VisualCLIP(SHARED_EMBEDDINGS)
VISUAL_PROVIDER_FACTORY = lambda: SHARED_VISION


FIXTURES = {
    "Downloads/doc_001.txt": "Transformer architecture research notes. Self-attention, multi-head attention, positional encoding, encoder and decoder.",
    "Downloads/paper_x7.txt": "Efficient transformer architecture for long documents using sparse attention. Research paper and experiments.",
    "Downloads/review_2024.txt": "A survey and review of transformer architecture research papers and attention mechanisms.",
    "Downloads/electrical.txt": "Electrical power transformer maintenance, voltage ratios, coils and substations.",
    "Notes/opaque_93.txt": "Attention mechanisms let a model weigh relevant tokens. Queries, keys and values produce contextual representations.",
    "Receipts/fee_receipt.txt": "Synthetic college fee receipt. Tuition paid. Receipt date 2026-11-02. No real personal information.",
    "Screenshots/ticket_october.txt": "Synthetic flight ticket screenshot OCR. Bengaluru to Delhi. Travel date 2026-10-19. Last month fixture.",
    "Internship/application.txt": "Internship application, resume checklist, cover letter and interview notes.",
}


class CommandIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class ConfirmIn(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=100)


def safe_session(value: str | None) -> str:
    return value if value and SESSION_RE.fullmatch(value) else secrets.token_hex(16)


def is_personal_mode() -> bool:
    return os.getenv("FLOWFILES_MODE", "demo").lower() in {"local", "personal", "desktop"}


def get_authorized_local_roots() -> list[Path]:
    """Returns strictly user-authorized folders. Never scans or exposes default user directories automatically."""
    custom_roots_str = os.getenv("FLOWFILES_LOCAL_ROOTS") or os.getenv("FLOWFILES_LOCAL_ROOT")
    if not custom_roots_str:
        return []
    authorized = []
    for entry in custom_roots_str.split(os.pathsep):
        entry = entry.strip()
        if entry:
            p = Path(entry).expanduser().resolve()
            if p.is_dir() and not p.is_symlink():
                authorized.append(p)
    return authorized


def state_for(sid: str) -> SessionState:
    with GLOBAL_LOCK:
        if sid not in SESSIONS:
            if is_personal_mode():
                # Independent personal workspace directory
                personal_root = (BASE / "personal_workspace").resolve()
                personal_root.mkdir(parents=True, exist_ok=True)
                # Populate only explicitly authorized directories
                auth_roots = get_authorized_local_roots()
                for auth_root in auth_roots:
                    # Represent authorized folder under personal_root securely.
                    # Reconcile the snapshot on every process start: the old
                    # one-time copy left deleted source files visible and
                    # prevented newly added files from being indexed.
                    link_target = personal_root / auth_root.name
                    try:
                        link_target.mkdir(parents=True, exist_ok=True)
                        source_files = {
                            child.name: child
                            for child in auth_root.iterdir()
                            if child.is_file() and not child.is_symlink()
                        }
                        # Remove only generated snapshot files no longer in
                        # the authorized source; never mutate the source tree.
                        for stale in link_target.iterdir():
                            if stale.is_file() and stale.name not in source_files:
                                stale.unlink()
                        for name, child in source_files.items():
                            target_file = link_target / name
                            if (not target_file.exists()
                                    or target_file.stat().st_size != child.stat().st_size
                                    or target_file.stat().st_mtime_ns != child.stat().st_mtime_ns):
                                shutil.copy2(child, target_file)
                    except OSError:
                        # Keep the existing snapshot available if a source
                        # file is transiently locked; indexing remains safe.
                        pass
                index = Index(personal_root, PROVIDER_FACTORY(), VISUAL_PROVIDER_FACTORY())
                restored_operations = {}
                for journal in index.applied_journals():
                    moves = [(item["source"], item["target"], item["hash"]) for item in journal["items"] if item.get("status") == "applied"]
                    restored_operations[journal["id"]] = Operation(journal["id"], moves, journal["status"])
                SESSIONS[sid] = SessionState(personal_root, index, operations=restored_operations)
            else:
                root = (BASE / "sessions" / sid).resolve()
                if BASE not in root.parents:
                    raise RuntimeError("invalid session root")
                root.mkdir(parents=True, exist_ok=True)
                for relative, content in FIXTURES.items():
                    target = root / relative
                    if not target.exists():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text(content, encoding="utf-8")
                generate_fixture_corpus(root)
                index = Index(root, PROVIDER_FACTORY(), VISUAL_PROVIDER_FACTORY())
                restored_operations = {}
                for journal in index.applied_journals():
                    moves = [(item["source"], item["target"], item["hash"]) for item in journal["items"] if item.get("status") == "applied"]
                    restored_operations[journal["id"]] = Operation(journal["id"], moves, journal["status"])
                SESSIONS[sid] = SessionState(root, index, operations=restored_operations)
        return SESSIONS[sid]


def start_index_warmup(state: SessionState) -> None:
    # Test clients create and destroy many isolated SQLite workspaces quickly;
    # avoid daemon warmup threads holding Windows file handles during cleanup.
    if "pytest" in sys.modules:
        return
    if state.index is None or state.index_warmup_state != "idle":
        return
    state.index_warmup_state = "warming"
    def warm() -> None:
        started = time.perf_counter()
        try:
            state.index.refresh()
            state.index_warmup_state = "ready"
        except Exception:
            state.index_warmup_state = "error"
            state.index.mark_refresh_error()
        finally:
            state.index_warmup_seconds = round(time.perf_counter() - started, 3)
    threading.Thread(target=warm, name="flowfiles-index-warmup", daemon=True).start()


def scoped(state: SessionState, relative: str) -> Path:
    if Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise HTTPException(400, "Unsafe path")
    path = (state.root / relative).resolve()
    if state.root != path and state.root not in path.parents:
        raise HTTPException(400, "Path escapes workspace")
    if path.is_symlink():
        raise HTTPException(400, "Links are not supported")
    return path


def file_hash(path: Path) -> str:
    return indexed_hash(path)


def list_files(state: SessionState) -> list[dict]:
    items = []
    for path in sorted(state.root.rglob("*")):
        if path.is_file() and not path.is_symlink() and not any(part.startswith(".") for part in path.relative_to(state.root).parts):
            rel = path.relative_to(state.root).as_posix()
            items.append({"id": rel, "name": path.name, "folder": str(path.parent.relative_to(state.root)).replace("\\", "/"), "size": path.stat().st_size})
    return items


def tokens(text: str) -> list[str]:
    return [w.lower() for w in WORD_RE.findall(text) if len(w) > 1 and w.lower() not in STOP]


def search(state: SessionState, query: str, exclude: list[str] | None = None, folder: str | None = None, extensions: set[str] | None = None, limit: int = 20, timing: dict | None = None) -> list[dict]:
    if state.index is not None:
        if state.index_warmup_state == "warming":
            refresh_seconds = 0.0
        else:
            _, refresh_seconds = state.index.ensure_fresh()
        retrieval_started = time.perf_counter()
        results = state.index.search(query, exclusions=exclude, folder=folder, extensions=extensions, limit=limit)
        if timing is not None:
            timing["index_refresh_seconds"] = round(refresh_seconds, 4)
            timing["retrieval_seconds"] = round(time.perf_counter() - retrieval_started, 4)
        return results
    docs = []
    for info in list_files(state):
        path = scoped(state, info["id"])
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        docs.append((info, text, Counter(tokens(text))))
    q = Counter(tokens(query))
    if not q:
        return []
    df = Counter(term for _, _, counts in docs for term in counts)
    results = []
    for info, text, counts in docs:
        low = text.lower()
        if exclude and any(term.lower() in low for term in exclude):
            continue
        common = set(q) & set(counts)
        dot = sum(q[t] * counts[t] * (math.log((len(docs) + 1) / (df[t] + 1)) + 1) ** 2 for t in common)
        qn = math.sqrt(sum((v * (math.log((len(docs) + 1) / (df[t] + 1)) + 1)) ** 2 for t, v in q.items()))
        dn = math.sqrt(sum((v * (math.log((len(docs) + 1) / (df[t] + 1)) + 1)) ** 2 for t, v in counts.items()))
        score = dot / (qn * dn) if qn and dn else 0
        if score > 0:
            first = min((low.find(t) for t in common if t in low), default=0)
            snippet = text[max(0, first - 45): first + 150].strip()
            results.append({**info, "score": round(score, 4), "snippet": snippet})
    return sorted(results, key=lambda x: (-x["score"], x["id"]))[:20]


def parse_destination(text: str) -> str:
    match = re.search(r"(?:into|to|in)\s+(?:a\s+)?(?:folder\s+)?([\w -]{2,60}?)(?:,|\s+but|\s+except|$)", text, re.I)
    raw = match.group(1).strip() if match else "Organized"
    raw = re.sub(r"[^\w -]", "", raw).strip(" .")
    return raw[:60] or "Organized"


def command_kind(text: str) -> Literal["move", "undo", "search"]:
    low = text.lower()
    if re.search(r"\b(undo|restore|wapas)\b", low):
        return "undo"
    if re.search(r"\b(move|put|organize|haaku|daal)\b", low):
        return "move"
    return "search"


app = FastAPI(title="FlowFiles", version="0.1.0")


@app.middleware("http")
async def session_middleware(request: Request, call_next):
    expected_token = None
    supplied_query_token = None
    sid = safe_session(request.cookies.get("flowfiles_session"))
    # Enforce loopback check for personal mode
    if is_personal_mode():
        client_host = request.client.host if request.client else "unknown"
        docker_personal = os.getenv("FLOWFILES_DOCKER_PERSONAL", "").lower() in {"1", "true", "yes"}
        if client_host not in {"127.0.0.1", "::1", "localhost", "testclient"} and not docker_personal:
            return Response("Access forbidden: personal mode requires loopback", status_code=403)
        expected_token = os.getenv("FLOWFILES_LOCAL_TOKEN")
        supplied_query_token = request.query_params.get("token")
        if expected_token:
            auth_header = request.headers.get("x-flowfiles-auth") or supplied_query_token
            auth_cookie = request.cookies.get("flowfiles_token")
            if auth_header != expected_token and auth_cookie != expected_token:
                return Response("Unauthorized: invalid local authentication token", status_code=401)
            if supplied_query_token == expected_token and auth_cookie != expected_token and request.method == "GET" and request.url.path == "/":
                response = RedirectResponse(url="/", status_code=303)
                response.set_cookie("flowfiles_token", expected_token, httponly=True, samesite="strict", secure=False, path="/")
                response.set_cookie("flowfiles_session", sid, httponly=True, samesite="strict", secure=False, path="/")
                return response

    request.state.sid = sid
    state_for(sid)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") != str(request.base_url).rstrip("/"):
            return Response("Origin rejected", status_code=403)
    response: Response = await call_next(request)
    response.set_cookie("flowfiles_session", sid, httponly=True, samesite="strict", secure=request.url.scheme == "https")
    if expected_token and supplied_query_token == expected_token:
        response.set_cookie("flowfiles_token", expected_token, httponly=True, samesite="strict", secure=False, path="/")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self'; script-src 'self'; media-src 'self' blob:"
    return response


@app.get("/api/health")
def health():
    return {"status": "ok", "mode": os.getenv("FLOWFILES_MODE", "demo")}


@app.get("/api/capabilities")
def capabilities(request: Request):
    state = state_for(request.state.sid)
    start_index_warmup(state)
    personal = is_personal_mode()
    authorized_roots = get_authorized_local_roots() if personal else []
    return {
        "runtime_mode": "personal" if personal else "demo",
        "workspace_label": "Personal workspace" if personal else "Synthetic demo workspace",
        "privacy_label": "Only your authorized folder is connected" if personal else "Safe sample workspace; no personal folders connected",
        "authorized_folder": authorized_roots[0].name if len(authorized_roots) == 1 else (f"{len(authorized_roots)} authorized folders" if authorized_roots else None),
        "authorized_folder_count": len(authorized_roots),
        "search": "fts5-multilingual-minilm-hybrid",
        "embedding_model": MultilingualMiniLM.model_id,
        "formats": ["pdf", "docx", "txt", "png", "jpg"],
        "ocr": "RapidOCR",
        "visual_retrieval": SHARED_VISION.model_id,
        **SPEECH.capabilities(start_warmup=True),
        "index_model_state": state.index_warmup_state,
        "index_warmup_seconds": state.index_warmup_seconds,
        "index_progress": state.index.status()["progress"],
    }


@app.get("/api/files")
def files(request: Request):
    return {"files": list_files(state_for(request.state.sid))}


@app.get("/api/index/status")
def index_status(request: Request):
    state = state_for(request.state.sid)
    return {**state.index.status(), "ready": True} if state.index else {"ready": False}


@app.get("/api/files/{file_id:path}/content")
def file_content(file_id: str, request: Request):
    path = scoped(state_for(request.state.sid), file_id)
    if not path.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(path, filename=path.name, headers={"Content-Disposition": f'inline; filename="{path.name}"'})


@app.post("/api/plans/{plan_id}/cancel")
def cancel_plan(plan_id: str, request: Request):
    plan = state_for(request.state.sid).plans.get(plan_id)
    if not plan or plan.status != "pending":
        raise HTTPException(409, "Plan cannot be cancelled")
    plan.status = "cancelled"
    return {"type": "cancelled", "message": "Plan cancelled."}


@app.get("/api/operations")
def operations(request: Request):
    state = state_for(request.state.sid)
    return {"operations": [{"id": op.id, "status": op.status, "count": len(op.moves)} for op in state.operations.values()]}


@app.get("/api/export")
def export_workspace(request: Request):
    state = state_for(request.state.sid)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for info in list_files(state):
            path = scoped(state, info["id"])
            archive.write(path, info["id"])
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="application/zip", headers={"Content-Disposition": "attachment; filename=flowfiles-export.zip"})


@app.post("/api/commands")
def commands(body: CommandIn, request: Request):
    state = state_for(request.state.sid)
    started = time.perf_counter()
    command_text = body.text
    if state.pending_plan_id and state.last_mutation_text and re.search(r"(except|exclude|leave out|ಬಿಟ್ಟು|छोड़)", body.text, re.I):
        old_plan = state.plans.get(state.pending_plan_id)
        if old_plan and old_plan.status == "pending":
            old_plan.status = "refined"
        command_text = f"{state.last_mutation_text} {body.text}"
    intent_started = time.perf_counter()
    intent = parse_intent(command_text)
    timing = {"intent_seconds": round(time.perf_counter() - intent_started, 4)}
    if intent.action == "confirm":
        if not state.pending_plan_id:
            return {"type": "error", "message": "Nothing is awaiting confirmation."}
        return confirm(state.pending_plan_id, ConfirmIn(idempotency_key=f"voice-{secrets.token_hex(12)}"), request)
    if intent.action == "cancel":
        if not state.pending_plan_id:
            return {"type": "cancelled", "message": "Nothing pending."}
        result = cancel_plan(state.pending_plan_id, request)
        state.pending_plan_id = None
        return result
    if intent.action == "undo":
        applied = [op for op in state.operations.values() if op.status == "applied"]
        if not applied:
            return {"type": "error", "message": "There is no operation to undo."}
        return undo_operation(applied[-1].id, request)
    if intent.action == "duplicates":
        groups = state.index.duplicate_groups() if state.index else []
        results = [{"id": item["id"], "name": Path(item["id"]).name, "folder": Path(item["id"]).parent.as_posix(), "snippet": f"{item['kind']} duplicate group", "score": 1.0, "duplicate_kind": item["kind"], "similarity": item.get("similarity")} for group in groups for item in group]
        state.last_results = [item["id"] for item in results]
        return {"type": "results", "message": f"Found {len(groups)} duplicate groups.", "results": results, "duplicate_groups": groups, "timing": {"intent_seconds": round(time.perf_counter() - intent_started, 4), "command_seconds": round(time.perf_counter() - started, 4)}}
    if intent.action == "open":
        if intent.selection is None or intent.selection >= len(state.last_results):
            return {"type": "clarification", "message": "Which result should I open?"}
        file_id = state.last_results[intent.selection]
        path = scoped(state, file_id)
        if not path.is_file():
            return {"type": "error", "message": "That result is no longer available."}
        return {"type": "preview", "message": f"Opening {path.name}.", "file": {"id": file_id, "name": path.name, "content_url": f"/api/files/{file_id}/content"}}
    if intent.action == "move" and intent.uncertainties:
        return {"type": "clarification", "message": "Which files should I move? No changes were made."}
    state.pending_plan_id = None
    results = search(state, intent.topic, intent.exclusions, intent.source, intent.extensions or None, 20 if intent.action == "move" else 8, timing)
    state.last_results = [result["id"] for result in results]
    timing["command_seconds"] = round(time.perf_counter() - started, 4)
    if intent.action == "search":
        return {"type": "results", "message": f"Found {len(results)} matches.", "results": results, "timing": timing}
    topic_terms = set(tokens(intent.topic))
    paper_requested = any(term.startswith("paper") for term in topic_terms)
    def safe_mutation_match(result: dict) -> bool:
        evidence = result["snippet"].lower()
        if paper_requested and "paper" not in evidence:
            return False
        if "transformer" in topic_terms and any(term in evidence for term in ("electrical transformer", "voltage", "substation", "coil")):
            return False
        return result["score"] >= 0.01 and (result.get("semantic_score", 0) >= 0.24 or result.get("visual_score", 0) >= 0.20)
    strong = [r for r in results if safe_mutation_match(r)]
    if not strong:
        return {"type": "error", "message": "No reliable files matched, so nothing was moved."}
    destination = intent.destination or "Organized"
    organization_text = command_text.casefold()
    by_vendor = "by vendor" in organization_text or "vendor-wise" in organization_text
    by_month = "by month" in organization_text or "monthly" in organization_text
    rename_invoice = "invoice number" in organization_text or "invoice no" in organization_text
    targets: dict[str, str] = {}
    if by_vendor or by_month or rename_invoice:
        for result in strong:
            evidence = extract_evidence(result.get("snippet", ""))
            if (by_vendor and not evidence.vendor) or (by_month and not evidence.date) or (rename_invoice and not evidence.invoice_number):
                continue
            folder_parts = [destination]
            if by_vendor:
                folder_parts.append(safe_name(evidence.vendor))
            if by_month:
                folder_parts.append(safe_name(evidence.date))
            filename = Path(result["id"]).name
            if rename_invoice and evidence.invoice_number:
                filename = safe_name(evidence.invoice_number) + Path(filename).suffix.lower()
            targets[result["id"]] = (Path(*folder_parts) / filename).as_posix()
        strong = [r for r in strong if r["id"] in targets]
        if not strong:
            return {"type": "error", "message": "No files had sufficient explicit evidence for that organization request; nothing was changed."}
    plan_id = secrets.token_hex(12)
    hashes = {r["id"]: file_hash(scoped(state, r["id"])) for r in strong}
    # Use keywords here: ``status`` precedes ``targets`` in the dataclass.
    # Passing targets positionally silently set status to a dict, causing
    # every confirmation to be rejected as a non-pending plan.
    state.plans[plan_id] = Plan(
        id=plan_id,
        files=list(hashes),
        destination=destination,
        hashes=hashes,
        expires=time.time() + 300,
        status="pending",
        targets=targets,
    )
    state.pending_plan_id = plan_id
    state.last_mutation_text = command_text
    return {"type": "plan", "plan_id": plan_id, "message": f"{len(strong)} files to {destination}. Move and rename them?" if targets else f"{len(strong)} files to {destination}. Move them?", "destination": destination, "files": [{**r, "target": targets.get(r["id"], (Path(destination) / Path(r["id"]).name).as_posix()), "evidence": extract_evidence(r.get("snippet", "")).__dict__} for r in strong], "excluded": intent.exclusions, "timing": timing}


@app.post("/api/plans/{plan_id}/confirm")
def confirm(plan_id: str, body: ConfirmIn, request: Request):
    state = state_for(request.state.sid)
    with state.lock:
        if body.idempotency_key in state.operations:
            return {"type": "completed", "message": "This operation was already applied.", "operation_id": body.idempotency_key}
        plan = state.plans.get(plan_id)
        if not plan or plan.status != "pending" or plan.expires < time.time():
            raise HTTPException(409, "Plan is missing, expired, or already used")
        moves = []
        for relative in plan.files:
            source = scoped(state, relative)
            if not source.is_file() or file_hash(source) != plan.hashes[relative]:
                raise HTTPException(409, "A planned file changed; please create a new plan")
            target_rel = plan.targets.get(relative, (Path(plan.destination) / source.name).as_posix())
            target = scoped(state, target_rel)
            if target.exists():
                raise HTTPException(409, f"Destination already exists: {target_rel}")
            moves.append((relative, target_rel, plan.hashes[relative]))
        operation = Operation(body.idempotency_key, moves)
        if state.index:
            state.index.journal(operation.id, "applying", {"plan_id": plan.id, "destination": plan.destination}, [{"source": s, "target": t, "hash": h, "status": "planned"} for s, t, h in moves], time.time())
        for source_rel, target_rel, _ in moves:
            source, target = scoped(state, source_rel), scoped(state, target_rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            source.rename(target)
        plan.status = "applied"
        state.pending_plan_id = None
        state.operations[operation.id] = operation
        if state.index:
            state.index.relocate(moves)
            state.index.journal(operation.id, "applied", {"plan_id": plan.id, "destination": plan.destination}, [{"source": s, "target": t, "hash": h, "status": "applied"} for s, t, h in moves], time.time())
        return {"type": "completed", "message": f"Moved {len(moves)} files.", "operation_id": operation.id}


@app.post("/api/operations/{operation_id}/undo")
def undo_operation(operation_id: str, request: Request):
    state = state_for(request.state.sid)
    with state.lock:
        operation = state.operations.get(operation_id)
        if not operation or operation.status != "applied":
            raise HTTPException(409, "Operation cannot be undone")
        for source_rel, target_rel, expected_hash in operation.moves:
            source, target = scoped(state, source_rel), scoped(state, target_rel)
            if not target.is_file() or file_hash(target) != expected_hash or source.exists():
                raise HTTPException(409, "Undo conflict: a file changed or its original path is occupied")
        for source_rel, target_rel, _ in reversed(operation.moves):
            source, target = scoped(state, source_rel), scoped(state, target_rel)
            source.parent.mkdir(parents=True, exist_ok=True)
            target.rename(source)
        operation.status = "reversed"
        if state.index:
            state.index.relocate([(target, source, expected_hash) for source, target, expected_hash in operation.moves])
            state.index.journal(operation.id, "reversed", {}, [{"source": s, "target": t, "hash": h, "status": "reversed"} for s, t, h in operation.moves], time.time())
        return {"type": "completed", "message": f"Restored {len(operation.moves)} files.", "operation_id": operation.id}


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    language_code: str = "en-IN"
    speaker: str | None = Field(default=None, max_length=64)


@app.post("/api/voice/speak")
def speak(body: SpeakIn):
    result = BULBUL.synthesize(body.text, body.language_code, body.speaker)
    if not result.get("audio_base64"):
        raise HTTPException(503, result.get("error") or "Sarvam TTS returned no audio")
    return result


@app.get("/api/voice/speakers")
def voice_speakers():
    """Audition candidates; availability is confirmed by each Bulbul response."""
    return {"provider": "sarvam", "model": BULBUL.model, "speakers": [
        {"id": "simran_en_customer", "label": "Simran · neutral English"},
        {"id": "kavya_en_customer", "label": "Kavya · warm English"},
        {"id": "arjun_en_customer", "label": "Arjun · neutral English"},
    ]}


@app.post("/api/voice/transcribe")
async def transcribe(audio: UploadFile, request: Request):
    total_started = time.perf_counter()
    upload_started = time.perf_counter()
    data = await audio.read(10 * 1024 * 1024 + 1)
    upload_seconds = time.perf_counter() - upload_started
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "Audio is too large")
    import tempfile
    suffix = Path(audio.filename or "audio.webm").suffix[:8]
    temp_path: Path | None = None
    try:
        disk_started = time.perf_counter()
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp:
            temp.write(data)
            temp_path = Path(temp.name)
        disk_seconds = time.perf_counter() - disk_started
        consent = request.headers.get("x-voice-cloud-consent", "").lower() == "true"
        VOICE_ACTIVE.set()
        try:
            result = SPEECH.transcribe(temp_path, allow_cloud=consent)
        finally:
            VOICE_ACTIVE.clear()
    except TranscriptionError as exc:
        raise HTTPException(503, str(exc)) from exc
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    if not result["text"] or result["no_speech_probability"] > 0.8:
        raise HTTPException(422, "No speech detected")
    concise_controls = {"yes", "confirm", "no", "cancel", "stop", "undo", "हाँ", "नहीं", "ಹೌದು", "ಬೇಡ", "ರದ್ದು"}
    confidence = result.get("transcription_confidence")
    if confidence is not None and confidence < 0.25 and result["text"].strip().casefold() not in concise_controls:
        raise HTTPException(422, "Speech was unclear; no command was executed")
    result["timing"] = {
        "upload_seconds": round(upload_seconds, 4),
        "temp_write_seconds": round(disk_seconds, 4),
        "stt_seconds": result["transcription_seconds"],
        "total_seconds": round(time.perf_counter() - total_started, 4),
    }
    return result


app.mount("/assets", StaticFiles(directory=STATIC), name="assets")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
