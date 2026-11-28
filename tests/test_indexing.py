from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np

from app.fixtures import generate_fixture_corpus
from app.indexing import Index, extract


class MeaningEmbeddings:
    model_id = "meaning-test-v1"
    dimension = 5

    concepts = {
        "attention": 0, "queries": 0, "keys": 0, "values": 0, "transformer": 0,
        "flight": 1, "ticket": 1, "bengaluru": 1, "delhi": 1,
        "receipt": 2, "fee": 2, "tuition": 2,
        "electrical": 3, "voltage": 3, "coils": 3,
        "internship": 4, "resume": 4, "interview": 4,
    }

    def encode(self, texts):
        vectors = []
        for text in texts:
            vector = np.zeros(self.dimension, dtype=np.float32)
            for word in text.lower().split():
                key = word.strip(".,:-")
                if key in self.concepts:
                    vector[self.concepts[key]] += 1
            norm = np.linalg.norm(vector)
            vectors.append(vector / norm if norm else vector)
        return np.asarray(vectors)


def test_real_extractors_and_incremental_index(tmp_path):
    generate_fixture_corpus(tmp_path)
    assert "Sparse Attention" in extract(tmp_path / "Downloads/rp_1049.pdf").text
    assert "Resume checklist" in extract(tmp_path / "Internship/x_220.docx").text

    index = Index(tmp_path, MeaningEmbeddings())
    first = index.refresh()
    assert first["indexed"] >= 8
    assert first["failed"] <= 4  # OCR availability is exercised separately on release host.
    second = index.refresh()
    assert second["indexed"] == 0
    assert second["unchanged"] == first["indexed"] + first["failed"]

    changed = tmp_path / "Academics/sem_notes_13.docx"
    from docx import Document
    document = Document(changed)
    document.add_paragraph("new unique attention material")
    document.save(changed)
    third = index.refresh()
    assert third["indexed"] == 1


def test_hybrid_retrieval_metadata_filter_and_persistence(tmp_path):
    generate_fixture_corpus(tmp_path)
    index = Index(tmp_path, MeaningEmbeddings())
    index.refresh()
    results = index.search("queries keys values", extensions={"docx"})
    assert results[0]["name"] == "sem_notes_13.docx"
    flight = index.search("flight ticket Bengaluru Delhi", folder="Screenshots")
    assert flight[0]["name"] == "img_4832.png"

    index.journal("op-persist", "applied", {"destination": "Research"}, [{"status": "applied"}], 1.0)
    reopened = Index(tmp_path, MeaningEmbeddings())
    with reopened.connect() as db:
        row = db.execute("SELECT status FROM operations WHERE id='op-persist'").fetchone()
    assert row["status"] == "applied"
    assert reopened.applied_journals()[0]["id"] == "op-persist"
