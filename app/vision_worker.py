from __future__ import annotations

import json
import sys
import os
import time
from pathlib import Path

import numpy as np
from PIL import Image
from huggingface_hub import snapshot_download
from sentence_transformers import SentenceTransformer


def main() -> None:
    total_started = time.perf_counter()
    payload = json.loads(sys.stdin.read())
    model_started = time.perf_counter()
    local_path = snapshot_download(payload["model_id"], local_files_only=True)
    model = SentenceTransformer(local_path, device="cpu", local_files_only=True)
    try:
        model[0].auto_model.config.torchscript = False
    except (AttributeError, IndexError):
        pass
    import torch
    torch.set_num_threads(max(1, int(os.getenv("FLOWFILES_VISION_THREADS", "1"))))
    model_seconds = time.perf_counter() - model_started
    images = []
    try:
        for raw_path in payload["paths"]:
            with Image.open(raw_path) as image:
                images.append(image.convert("RGB").copy())
        image_started = time.perf_counter()
        image_vectors = model.encode(images, batch_size=4, show_progress_bar=False, normalize_embeddings=True, convert_to_numpy=True) if images else np.empty((0, 512), dtype=np.float32)
        image_seconds = time.perf_counter() - image_started
        concept_started = time.perf_counter()
        concept_vectors = model.encode(payload["concepts"], batch_size=16, show_progress_bar=False, normalize_embeddings=True, convert_to_numpy=True)
        concept_seconds = time.perf_counter() - concept_started
        timings = np.asarray([model_seconds, image_seconds, concept_seconds, time.perf_counter() - total_started], dtype=np.float64)
        np.savez_compressed(payload["output"], images=np.asarray(image_vectors, dtype=np.float32), concepts=np.asarray(concept_vectors, dtype=np.float32), timings=timings)
    finally:
        for image in images:
            image.close()


if __name__ == "__main__":
    main()
