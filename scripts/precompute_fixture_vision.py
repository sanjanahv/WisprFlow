"""Build-time helper for the synthetic corpus; output is keyed by image content hash."""
from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from huggingface_hub import snapshot_download
from sentence_transformers import SentenceTransformer

from app.fixtures import generate_fixture_corpus
from app.vision import CONCEPT_PAIRS, VisualCLIP


def digest(path: Path) -> str:
    value = hashlib.sha256()
    value.update(path.read_bytes())
    return value.hexdigest()


with tempfile.TemporaryDirectory(prefix="flowfiles-precompute-") as directory:
    root = Path(directory)
    generate_fixture_corpus(root)
    paths = sorted(path for path in root.rglob("*") if path.suffix.lower() in {".png", ".jpg", ".jpeg"})
    local_path = snapshot_download(VisualCLIP.model_id, local_files_only=True)
    model = SentenceTransformer(local_path, device="cpu", local_files_only=True)
    images = []
    try:
        for path in paths:
            with Image.open(path) as image:
                images.append(image.convert("RGB").copy())
        image_vectors = model.encode(images, batch_size=8, show_progress_bar=False, normalize_embeddings=True, convert_to_numpy=True)
        labels = sorted({output for _, output in CONCEPT_PAIRS})
        concept_vectors = model.encode(labels, batch_size=16, show_progress_bar=False, normalize_embeddings=True, convert_to_numpy=True)
        destination = Path("app/fixture_assets/visual_vectors.npz")
        np.savez_compressed(destination, hashes=np.asarray([digest(path) for path in paths]), images=np.asarray(image_vectors, dtype=np.float32), concept_labels=np.asarray(labels), concepts=np.asarray(concept_vectors, dtype=np.float32))
        print(f"wrote {destination} for {len(paths)} images and {len(labels)} concepts")
    finally:
        for image in images:
            image.close()
