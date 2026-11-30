from __future__ import annotations

import hashlib
import json
import math
import mimetypes
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

EXTRACTOR_VERSION = "2026-11-28.1"
SUPPORTED = {".txt", ".md", ".pdf", ".docx", ".png", ".jpg", ".jpeg"}
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_TEXT_CHARS = 250_000


class EmbeddingProvider(Protocol):
    model_id: str
    dimension: int

    def encode(self, texts: list[str]) -> np.ndarray: ...


class MultilingualMiniLM:
    """Lazy, genuine multilingual SentenceTransformer provider."""

    model_id = os.getenv(
        "FLOWFILES_EMBEDDING_MODEL",
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    )

    def __init__(self) -> None:
        self._model = None
        self._lock = threading.Lock()
        self.dimension = 384

    def _load(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer
                    from huggingface_hub import snapshot_download

                    local_path = snapshot_download(self.model_id, local_files_only=True)
                    self._model = SentenceTransformer(local_path, device="cpu", local_files_only=True)
                    self.dimension = self._model.get_sentence_embedding_dimension()
        return self._model

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        values = self._load().encode(
            texts,
            batch_size=16,
            show_progress_bar=False,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return np.asarray(values, dtype=np.float32)


@dataclass(frozen=True)
class Extracted:
    text: str
    mime: str
    metadata: dict[str, str | int | float | None]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def _ocr_image(path: Path) -> str:
    try:
        from rapidocr_onnxruntime import RapidOCR

        result, _ = RapidOCR()(str(path))
        return "\n".join(item[1] for item in (result or []))
    except ImportError:
        try:
            import pytesseract
            from PIL import Image

            return pytesseract.image_to_string(Image.open(path), lang="eng+hin+kan")
        except Exception as exc:
            raise RuntimeError("No working OCR provider is installed") from exc


def extract(path: Path) -> Extracted:
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("file exceeds extraction limit")
    suffix = path.suffix.lower()
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    metadata: dict[str, str | int | float | None] = {
        "mtime": path.stat().st_mtime,
        "date_source": "filesystem_modified",
    }
    if suffix in {".txt", ".md"}:
        text = path.read_text(encoding="utf-8", errors="replace")
    elif suffix == ".pdf":
        import fitz

        with fitz.open(path) as document:
            metadata["pages"] = len(document)
            text = "\n".join(page.get_text("text") for page in document[:50])
    elif suffix == ".docx":
        from docx import Document

        document = Document(path)
        text = "\n".join(p.text for p in document.paragraphs)
    elif suffix in {".png", ".jpg", ".jpeg"}:
        from PIL import Image, ExifTags

        with Image.open(path) as image:
            metadata["width"], metadata["height"] = image.size
            exif = image.getexif()
            for tag, value in exif.items():
                if ExifTags.TAGS.get(tag) == "DateTimeOriginal":
                    metadata["capture_date"] = str(value)
                    metadata["date_source"] = "exif_capture"
                    break
        text = _ocr_image(path)
        metadata["content_source"] = "ocr"
    else:
        raise ValueError("unsupported file type")
    return Extracted(text[:MAX_TEXT_CHARS].strip(), mime, metadata)


def chunks(text: str, size: int = 90, overlap: int = 15) -> list[str]:
    words = text.split()
    if not words:
        return []
    step = max(1, size - overlap)
    return [" ".join(words[start : start + size]) for start in range(0, len(words), step)]


SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS files (
 id INTEGER PRIMARY KEY,
 relative_path TEXT NOT NULL UNIQUE,
 content_hash TEXT NOT NULL,
 size INTEGER NOT NULL,
 mtime REAL NOT NULL,
 mime TEXT NOT NULL,
 metadata_json TEXT NOT NULL,
 extractor_version TEXT NOT NULL,
 status TEXT NOT NULL,
 error TEXT
);
CREATE TABLE IF NOT EXISTS chunks (
 id INTEGER PRIMARY KEY,
 file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
 ordinal INTEGER NOT NULL,
 text TEXT NOT NULL,
 vector BLOB NOT NULL,
 model_id TEXT NOT NULL,
 UNIQUE(file_id, ordinal, model_id)
);
CREATE TABLE IF NOT EXISTS visuals (
 file_id INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
 vector BLOB NOT NULL, model_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS visual_concepts (
 label TEXT NOT NULL, vector BLOB NOT NULL, model_id TEXT NOT NULL,
 PRIMARY KEY(label, model_id)
);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, content='chunks', content_rowid='id', tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN INSERT INTO chunks_fts(rowid,text) VALUES(new.id,new.text); END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN INSERT INTO chunks_fts(chunks_fts,rowid,text) VALUES('delete',old.id,old.text); END;
CREATE TABLE IF NOT EXISTS operations (
 id TEXT PRIMARY KEY, status TEXT NOT NULL, plan_json TEXT NOT NULL,
 journal_json TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL
);
"""


class Index:
    def __init__(self, root: Path, provider: EmbeddingProvider | None = None, visual_provider=None):
        self.root = root.resolve()
        self.provider = provider or MultilingualMiniLM()
        self.visual_provider = visual_provider
        self.db_path = self.root / ".flowfiles.sqlite3"
        self._lock = threading.RLock()
        self._last_refresh = 0.0
        self._progress_lock = threading.Lock()
        self._progress = {"state": "idle", "stage": "ready", "processed": 0, "total": 0}
        with self.connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.db_path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
        finally:
            db.close()

    def refresh(self) -> dict[str, int]:
        stats = {"indexed": 0, "unchanged": 0, "failed": 0, "removed": 0}
        discovered: set[str] = set()
        pending: list[tuple[Path, str, str, Extracted, list[str]]] = []
        candidates = [path for path in sorted(self.root.rglob("*")) if path.is_file() and not path.is_symlink() and not path.name.startswith(".flowfiles") and path.suffix.lower() in SUPPORTED]
        with self._progress_lock:
            self._progress = {"state": "indexing", "stage": "scanning", "processed": 0, "total": len(candidates)}
        with self._lock, self.connect() as db:
            existing = {row["relative_path"]: row for row in db.execute("SELECT * FROM files")}
            visual_existing = {row["relative_path"] for row in db.execute("SELECT f.relative_path FROM visuals v JOIN files f ON f.id=v.file_id WHERE v.model_id=?", (self.visual_provider.model_id,))} if self.visual_provider else set()
            concept_count = db.execute("SELECT COUNT(*) FROM visual_concepts WHERE model_id=?", (self.visual_provider.model_id,)).fetchone()[0] if self.visual_provider else 0
            # Hydrate persisted concept vectors after a process restart.  Without
            # this, an already-indexed workspace could skip visual encoding yet
            # leave the provider with an empty in-memory concept cache.
            if self.visual_provider and concept_count and not self.visual_provider.clip_concepts:
                rows = db.execute("SELECT label, vector FROM visual_concepts WHERE model_id=?", (self.visual_provider.model_id,)).fetchall()
                self.visual_provider.clip_concepts = {
                    row["label"]: np.frombuffer(row["vector"], dtype=np.float32).copy()
                    for row in rows
                }
            for ordinal, path in enumerate(candidates, 1):
                relative = path.relative_to(self.root).as_posix()
                discovered.add(relative)
                content_hash = sha256(path)
                old = existing.get(relative)
                needs_visual = self.visual_provider is not None and path.suffix.lower() in {".png", ".jpg", ".jpeg"}
                if old and old["content_hash"] == content_hash and old["extractor_version"] == EXTRACTOR_VERSION and (not needs_visual or relative in visual_existing):
                    stats["unchanged"] += 1
                    continue
                try:
                    item = extract(path)
                    pieces = chunks(item.text)
                    pending.append((path, relative, content_hash, item, pieces))
                except Exception as exc:
                    with db:
                        db.execute(
                            "INSERT INTO files(relative_path,content_hash,size,mtime,mime,metadata_json,extractor_version,status,error) VALUES(?,?,?,?,?,?,?,?,?) "
                            "ON CONFLICT(relative_path) DO UPDATE SET content_hash=excluded.content_hash,status='failed',error=excluded.error",
                            (relative, content_hash, path.stat().st_size, path.stat().st_mtime, "application/octet-stream", "{}", EXTRACTOR_VERSION, "failed", str(exc)[:300]),
                        )
                    stats["failed"] += 1
                finally:
                    with self._progress_lock:
                        self._progress.update(stage="extracting", processed=ordinal)

            all_pieces = [piece for _, _, _, _, pieces in pending for piece in pieces]
            with self._progress_lock:
                self._progress.update(stage="text embeddings")
            all_vectors = self.provider.encode(all_pieces)
            visual_pending = [(path, relative) for path, relative, _, _, _ in pending if path.suffix.lower() in {".png", ".jpg", ".jpeg"}]
            if self.visual_provider and (visual_pending or concept_count == 0):
                with self._progress_lock:
                    self._progress.update(stage="visual indexing")
                visual_vectors = self.visual_provider.encode_images([item[0] for item in visual_pending])
            else:
                visual_vectors = []
            visual_by_relative = {relative: vector for (_, relative), vector in zip(visual_pending, visual_vectors)}
            if self.visual_provider and self.visual_provider.clip_concepts:
                with db:
                    db.executemany("INSERT OR REPLACE INTO visual_concepts(label,vector,model_id) VALUES(?,?,?)", [(label, vector.astype(np.float32).tobytes(), self.visual_provider.model_id) for label, vector in self.visual_provider.clip_concepts.items()])
            cursor = 0
            for path, relative, content_hash, item, pieces in pending:
                vectors = all_vectors[cursor : cursor + len(pieces)]
                cursor += len(pieces)
                with db:
                    db.execute(
                        "INSERT INTO files(relative_path,content_hash,size,mtime,mime,metadata_json,extractor_version,status,error) VALUES(?,?,?,?,?,?,?,?,NULL) "
                        "ON CONFLICT(relative_path) DO UPDATE SET content_hash=excluded.content_hash,size=excluded.size,mtime=excluded.mtime,mime=excluded.mime,metadata_json=excluded.metadata_json,extractor_version=excluded.extractor_version,status='ready',error=NULL",
                        (relative, content_hash, path.stat().st_size, path.stat().st_mtime, item.mime, json.dumps(item.metadata), EXTRACTOR_VERSION, "ready"),
                    )
                    file_id = db.execute("SELECT id FROM files WHERE relative_path=?", (relative,)).fetchone()[0]
                    db.execute("DELETE FROM chunks WHERE file_id=?", (file_id,))
                    db.executemany(
                        "INSERT INTO chunks(file_id,ordinal,text,vector,model_id) VALUES(?,?,?,?,?)",
                        [(file_id, n, piece, vector.astype(np.float32).tobytes(), self.provider.model_id) for n, (piece, vector) in enumerate(zip(pieces, vectors))],
                    )
                    db.execute("DELETE FROM visuals WHERE file_id=?", (file_id,))
                    if relative in visual_by_relative:
                        db.execute("INSERT INTO visuals(file_id,vector,model_id) VALUES(?,?,?)", (file_id, visual_by_relative[relative].astype(np.float32).tobytes(), self.visual_provider.model_id))
                stats["indexed"] += 1
            for relative in set(existing) - discovered:
                with db:
                    db.execute("DELETE FROM files WHERE relative_path=?", (relative,))
                stats["removed"] += 1
        self._last_refresh = time.monotonic()
        with self._progress_lock:
            self._progress = {"state": "ready", "stage": "ready", "processed": len(candidates), "total": len(candidates)}
        return stats

    def ensure_fresh(self, max_age_seconds: float = 10.0) -> tuple[dict[str, int] | None, float]:
        """Avoid repeated full workspace scans during a burst of voice commands."""
        started = time.perf_counter()
        stats = None
        if time.monotonic() - self._last_refresh >= max_age_seconds:
            stats = self.refresh()
        return stats, time.perf_counter() - started

    @staticmethod
    def _fts_query(query: str) -> str:
        terms = [term.replace('"', '') for term in query.lower().split() if len(term) > 1]
        return " OR ".join(f'"{term}"' for term in terms[:20])

    def search(
        self,
        query: str,
        limit: int = 20,
        folder: str | None = None,
        extensions: set[str] | None = None,
        exclusions: list[str] | None = None,
        modified_after: float | None = None,
        modified_before: float | None = None,
    ) -> list[dict]:
        query_vector = self.provider.encode([query])[0]
        lexical: dict[int, int] = {}
        semantic: list[tuple[int, float]] = []
        with self.connect() as db:
            fts = self._fts_query(query)
            if fts:
                rows = db.execute("SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts) LIMIT 100", (fts,)).fetchall()
                lexical = {row[0]: rank for rank, row in enumerate(rows, 1)}
            for row in db.execute("SELECT id, vector FROM chunks WHERE model_id=?", (self.provider.model_id,)):
                vector = np.frombuffer(row["vector"], dtype=np.float32)
                if vector.size == query_vector.size:
                    semantic.append((row["id"], float(np.dot(query_vector, vector))))
            semantic.sort(key=lambda item: item[1], reverse=True)
            semantic_rank = {chunk_id: rank for rank, (chunk_id, _) in enumerate(semantic[:100], 1)}
            semantic_score = dict(semantic)
            candidates = set(lexical) | set(semantic_rank)
            fused = sorted(candidates, key=lambda cid: -((1 / (60 + lexical[cid]) if cid in lexical else 0) + (1 / (60 + semantic_rank[cid]) if cid in semantic_rank else 0)))
            by_file: dict[int, dict] = {}
            for chunk_id in fused:
                row = db.execute("SELECT c.text,c.ordinal,f.* FROM chunks c JOIN files f ON f.id=c.file_id WHERE c.id=?", (chunk_id,)).fetchone()
                if not row or row["status"] != "ready":
                    continue
                relative = row["relative_path"]
                if folder and not relative.lower().startswith(folder.lower().rstrip("/") + "/"):
                    continue
                if extensions and Path(relative).suffix.lower().lstrip(".") not in extensions:
                    continue
                if modified_after is not None and row["mtime"] < modified_after:
                    continue
                if modified_before is not None and row["mtime"] >= modified_before:
                    continue
                if exclusions and any(term.lower() in row["text"].lower() for term in exclusions):
                    continue
                if chunk_id not in lexical and semantic_score.get(chunk_id, 0) < 0.34:
                    continue
                rrf = (1 / (60 + lexical[chunk_id]) if chunk_id in lexical else 0) + (1 / (60 + semantic_rank[chunk_id]) if chunk_id in semantic_rank else 0)
                current = by_file.get(row["id"])
                if current is None or rrf > current["score"]:
                    by_file[row["id"]] = {
                        "id": relative,
                        "name": Path(relative).name,
                        "folder": Path(relative).parent.as_posix(),
                        "score": round(rrf, 6),
                        "semantic_score": round(semantic_score.get(chunk_id, 0), 4),
                        "snippet": row["text"][:240],
                        "mime": row["mime"],
                        "metadata": json.loads(row["metadata_json"]),
                    }
            if self.visual_provider is not None:
                bridge_score, ranked_concepts = self.visual_provider.rank_concepts(query)
                concepts = [label for label, _ in ranked_concepts]
                concept_vectors = []
                concept_weights = []
                for label, weight in ranked_concepts:
                    concept_row = db.execute("SELECT vector FROM visual_concepts WHERE label=? AND model_id=?", (label, self.visual_provider.model_id)).fetchone()
                    if concept_row:
                        concept_vectors.append(np.frombuffer(concept_row["vector"], dtype=np.float32))
                        concept_weights.append(max(0.01, weight))
                visual_query = np.average(np.asarray(concept_vectors), axis=0, weights=concept_weights) if concept_vectors else np.empty(0, dtype=np.float32)
                if visual_query.size:
                    visual_query = visual_query / max(np.linalg.norm(visual_query), 1e-8)
                if bridge_score >= 0.45 and visual_query.size:
                    for row in db.execute("SELECT v.vector,f.* FROM visuals v JOIN files f ON f.id=v.file_id WHERE v.model_id=? AND f.status='ready'", (self.visual_provider.model_id,)):
                        relative = row["relative_path"]
                        if folder and not relative.lower().startswith(folder.lower().rstrip("/") + "/"):
                            continue
                        if extensions and Path(relative).suffix.lower().lstrip(".") not in extensions:
                            continue
                        score = float(np.dot(visual_query, np.frombuffer(row["vector"], dtype=np.float32)))
                        if score < 0.28:
                            continue
                        item = by_file.get(row["id"])
                        if item:
                            item["score"] = round(item["score"] + score / 4, 6)
                            item["visual_score"] = round(score, 4)
                        else:
                            by_file[row["id"]] = {"id": relative, "name": Path(relative).name, "folder": Path(relative).parent.as_posix(), "score": round(score / 4, 6), "semantic_score": 0.0, "visual_score": round(score, 4), "snippet": f"Visual match: {', '.join(concepts)}", "mime": row["mime"], "metadata": json.loads(row["metadata_json"])}
            return sorted(by_file.values(), key=lambda item: (-item["score"], item["id"]))[:limit]

    def status(self) -> dict:
        with self.connect() as db:
            counts = {row["status"]: row["n"] for row in db.execute("SELECT status,COUNT(*) n FROM files GROUP BY status")}
            chunks_count = db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
            visuals_count = db.execute("SELECT COUNT(*) FROM visuals").fetchone()[0]
        with self._progress_lock:
            progress = dict(self._progress)
        return {"total": sum(counts.values()), "indexed": counts.get("ready", 0), "failed": counts.get("failed", 0), "chunks": chunks_count, "visuals": visuals_count, "model": self.provider.model_id, "visual_model": self.visual_provider.model_id if self.visual_provider else None, "progress": progress}

    def duplicate_groups(self, near_threshold: float = 0.985) -> list[list[dict]]:
        """Return exact byte duplicates and high-confidence image near-duplicates.

        This is read-only; callers still need the normal confirmation flow for
        any subsequent organization action.
        """
        groups: list[list[dict]] = []
        with self.connect() as db:
            exact = db.execute("SELECT content_hash, GROUP_CONCAT(relative_path, char(10)) paths, COUNT(*) n FROM files WHERE status='ready' GROUP BY content_hash HAVING n > 1").fetchall()
            for row in exact:
                groups.append([{"id": path, "kind": "exact", "hash": row["content_hash"]} for path in row["paths"].split("\n")])
            if self.visual_provider:
                rows = db.execute("SELECT f.relative_path, v.vector FROM visuals v JOIN files f ON f.id=v.file_id WHERE f.status='ready' AND v.model_id=?", (self.visual_provider.model_id,)).fetchall()
                vectors = [(row["relative_path"], np.frombuffer(row["vector"], dtype=np.float32)) for row in rows]
                used: set[str] = set()
                for index, (relative, vector) in enumerate(vectors):
                    if relative in used:
                        continue
                    matches = [{"id": relative, "kind": "near"}]
                    norm = max(float(np.linalg.norm(vector)), 1e-8)
                    for other, other_vector in vectors[index + 1:]:
                        if other in used:
                            continue
                        score = float(np.dot(vector, other_vector) / (norm * max(float(np.linalg.norm(other_vector)), 1e-8)))
                        if score >= near_threshold:
                            matches.append({"id": other, "kind": "near", "similarity": round(score, 4)})
                    if len(matches) > 1:
                        used.update(item["id"] for item in matches)
                        groups.append(matches)
        return groups

    def mark_refresh_error(self) -> None:
        with self._progress_lock:
            self._progress.update(state="error", stage="indexing error")

    def relocate(self, moves: list[tuple[str, str, str]]) -> None:
        """Update paths after verified renames without extracting or embedding unchanged bytes."""
        with self._lock, self.connect() as db, db:
            for source, target, expected_hash in moves:
                row = db.execute("SELECT content_hash FROM files WHERE relative_path=?", (source,)).fetchone()
                if not row or row["content_hash"] != expected_hash:
                    raise RuntimeError("index relocation hash mismatch")
                db.execute("UPDATE files SET relative_path=? WHERE relative_path=?", (target, source))
        self._last_refresh = time.monotonic()

    def journal(self, operation_id: str, status: str, plan: dict, journal: list[dict], timestamp: float) -> None:
        with self.connect() as db, db:
            db.execute(
                "INSERT INTO operations(id,status,plan_json,journal_json,created_at,updated_at) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET status=excluded.status,journal_json=excluded.journal_json,updated_at=excluded.updated_at",
                (operation_id, status, json.dumps(plan), json.dumps(journal), timestamp, timestamp),
            )

    def applied_journals(self) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT id,status,journal_json FROM operations WHERE status='applied' ORDER BY created_at").fetchall()
        return [{"id": row["id"], "status": row["status"], "items": json.loads(row["journal_json"])} for row in rows]
