from pathlib import Path
import io
import zipfile

import pytest
from fastapi.testclient import TestClient

import app.main as main


class TestEmbeddings:
    model_id = "test-hashed-v1"
    dimension = 64

    def encode(self, texts):
        import hashlib
        import numpy as np
        import re

        output = []
        for text in texts:
            vector = np.zeros(self.dimension, dtype=np.float32)
            for word in re.findall(r"\w+", text.lower()):
                vector[int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % self.dimension] += 1
            norm = np.linalg.norm(vector)
            output.append(vector / norm if norm else vector)
        return np.asarray(output, dtype=np.float32)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "BASE", tmp_path.resolve())
    monkeypatch.setattr(main, "PROVIDER_FACTORY", TestEmbeddings)
    monkeypatch.setattr(main, "VISUAL_PROVIDER_FACTORY", lambda: None)
    main.SESSIONS.clear()
    with TestClient(main.app) as value:
        yield value


def test_health_and_seeded_files(client):
    assert client.get("/api/health").json()["status"] == "ok"
    files = client.get("/api/files").json()["files"]
    assert len(files) >= len(main.FIXTURES) + 10
    assert all(not Path(item["id"]).is_absolute() for item in files)


def test_incomplete_move_fails_closed(client):
    data = client.post("/api/commands", json={"text": "move files"}).json()
    assert data["type"] == "clarification"
    assert "No changes" in data["message"]


def test_content_search_ignores_opaque_filename(client):
    data = client.post("/api/commands", json={"text": "Find notes about queries keys and values"}).json()
    assert data["type"] == "results"
    assert data["results"][0]["name"] in {"opaque_93.txt", "sem_notes_13.docx"}
    assert "quer" in data["results"][0]["snippet"].lower()


def test_move_requires_plan_then_undoes(client):
    command = "Move transformer architecture research papers into Transformer Research, but leave out surveys"
    plan = client.post("/api/commands", json={"text": command}).json()
    assert plan["type"] == "plan"
    assert all("review_2024" not in f["id"] for f in plan["files"])
    before = {f["id"] for f in client.get("/api/files").json()["files"]}
    completed = client.post(f"/api/plans/{plan['plan_id']}/confirm", json={"idempotency_key": "operation-123"}).json()
    assert completed["type"] == "completed"
    retry = client.post(f"/api/plans/{plan['plan_id']}/confirm", json={"idempotency_key": "operation-123"}).json()
    assert retry["type"] == "completed" and "already" in retry["message"]
    after = {f["id"] for f in client.get("/api/files").json()["files"]}
    assert before != after
    restored = client.post("/api/operations/operation-123/undo").json()
    assert restored["type"] == "completed"
    assert {f["id"] for f in client.get("/api/files").json()["files"]} == before


def test_sessions_cannot_see_each_others_moves(client):
    other = TestClient(main.app)
    plan = client.post("/api/commands", json={"text": "Move attention transformer research into Research"}).json()
    client.post(f"/api/plans/{plan['plan_id']}/confirm", json={"idempotency_key": "operation-abc"})
    assert {f["id"] for f in client.get("/api/files").json()["files"]} != {f["id"] for f in other.get("/api/files").json()["files"]}


def test_stale_hash_prevents_move(client):
    plan = client.post("/api/commands", json={"text": "Move transformer architecture research into Research"}).json()
    sid = client.cookies.get("flowfiles_session")
    state = main.state_for(sid)
    target = main.scoped(state, plan["files"][0]["id"])
    target.write_text(target.read_text() + " changed", encoding="utf-8")
    response = client.post(f"/api/plans/{plan['plan_id']}/confirm", json={"idempotency_key": "operation-stale"})
    assert response.status_code == 409


def test_path_traversal_rejected(client):
    sid = client.cookies.get("flowfiles_session") or client.get("/api/files").cookies.get("flowfiles_session")
    with pytest.raises(Exception):
        main.scoped(main.state_for(sid), "../escape.txt")


def test_cancelled_plan_cannot_execute(client):
    plan = client.post("/api/commands", json={"text": "Move transformer architecture into Research"}).json()
    assert client.post(f"/api/plans/{plan['plan_id']}/cancel").json()["type"] == "cancelled"
    response = client.post(f"/api/plans/{plan['plan_id']}/confirm", json={"idempotency_key": "cancelled-op"})
    assert response.status_code == 409


def test_export_contains_only_workspace_relative_files(client):
    response = client.get("/api/export")
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = archive.namelist()
    assert len(names) >= len(main.FIXTURES) + 10
    assert all(not Path(name).is_absolute() and ".." not in Path(name).parts for name in names)


def test_cross_origin_write_is_rejected(client):
    response = client.post(
        "/api/commands",
        json={"text": "Find fee receipt"},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403


def test_spoken_confirmation_and_result_context(client):
    search = client.post("/api/commands", json={"text": "Find transformer attention research"}).json()
    assert search["type"] == "results" and len(search["results"]) >= 2
    preview = client.post("/api/commands", json={"text": "Open the second one"}).json()
    assert preview["type"] == "preview"
    assert preview["file"]["id"] == search["results"][1]["id"]

    plan = client.post("/api/commands", json={"text": "Move transformer research papers into Research except surveys"}).json()
    assert plan["type"] == "plan"
    completed = client.post("/api/commands", json={"text": "Yes, confirm."}).json()
    assert completed["type"] == "completed"


def test_spoken_refinement_invalidates_old_plan(client):
    first = client.post("/api/commands", json={"text": "Move transformer research papers into Research"}).json()
    assert first["type"] == "plan"
    refined = client.post("/api/commands", json={"text": "Exclude surveys"}).json()
    assert refined["type"] == "plan"
    assert refined["plan_id"] != first["plan_id"]
    stale = client.post(f"/api/plans/{first['plan_id']}/confirm", json={"idempotency_key": "old-plan-op"})
    assert stale.status_code == 409


def test_uncertain_move_fails_closed_and_collision_is_preserved(client):
    uncertain = client.post("/api/commands", json={"text": "Move documents about zxqv nonexistent topic into Mystery"}).json()
    assert uncertain["type"] == "error"
    assert "nothing was moved" in uncertain["message"].lower()

    plan = client.post("/api/commands", json={"text": "Move transformer research papers into Research except surveys"}).json()
    state = main.state_for(client.cookies.get("flowfiles_session"))
    source = main.scoped(state, plan["files"][0]["id"])
    collision = main.scoped(state, f"Research/{source.name}")
    collision.parent.mkdir(parents=True, exist_ok=True)
    collision.write_text("existing content must survive", encoding="utf-8")
    response = client.post(f"/api/plans/{plan['plan_id']}/confirm", json={"idempotency_key": "collision-op"})
    assert response.status_code == 409
    assert collision.read_text(encoding="utf-8") == "existing content must survive"
    assert source.exists()


def test_kannada_typed_query_uses_multilingual_intent_aliases(client):
    result = client.post("/api/commands", json={"text": "ಇಂಟರ್ನ್‌ಶಿಪ್ ರೆಸ್ಯೂಮ್ ಮತ್ತು ಸಂದರ್ಶನ ದಾಖಲೆಗಳನ್ನು ಹುಡುಕು"}).json()
    assert result["type"] == "results"
    assert any(item["folder"] == "Internship" for item in result["results"])


def test_search_uses_committed_index_while_refresh_is_warming(tmp_path):
    class ExistingIndex:
        def ensure_fresh(self):
            raise AssertionError("foreground search must not wait for background indexing")

        def search(self, query, **kwargs):
            return [{"id": "Photos/p_7f21.png", "name": "p_7f21.png", "folder": "Photos"}]

    state = main.SessionState(tmp_path, ExistingIndex(), index_warmup_state="warming")
    timing = {}
    results = main.search(state, "red bicycle", timing=timing)
    assert results[0]["name"] == "p_7f21.png"
    assert timing["index_refresh_seconds"] == 0.0
