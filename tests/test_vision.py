from pathlib import Path

import numpy as np
from PIL import Image

from app.indexing import Index


class EmptyTextEmbeddings:
    model_id = "empty-text-v1"
    dimension = 2

    def encode(self, texts):
        return np.asarray([[1.0, 0.0] for _ in texts], dtype=np.float32)


class PixelVisualEmbeddings:
    model_id = "pixel-visual-v1"
    clip_concepts = {"red object": np.asarray([1.0, 0.0], dtype=np.float32), "blue object": np.asarray([0.0, 1.0], dtype=np.float32)}

    def encode_images(self, paths):
        rows = []
        for path in paths:
            pixel = np.asarray(Image.open(path).convert("RGB")).mean(axis=(0, 1))
            vector = np.asarray([pixel[0], pixel[2]], dtype=np.float32)
            rows.append(vector / np.linalg.norm(vector))
        return np.asarray(rows, dtype=np.float32)

    def encode_query(self, query):
        vector = np.asarray([1.0, 0.0] if "bicycle" in query else [0.0, 1.0], dtype=np.float32)
        return vector, 0.9, ["a red bicycle"]

    def rank_concepts(self, query):
        label = "red object" if "bicycle" in query else "blue object"
        return 0.9, [(label, 0.9)]


def test_visual_vectors_retrieve_opaque_non_text_image_incrementally(tmp_path: Path):
    red = tmp_path / "x_019.png"
    blue = tmp_path / "z_882.png"
    Image.new("RGB", (60, 40), "red").save(red)
    Image.new("RGB", (60, 40), "blue").save(blue)
    index = Index(tmp_path, EmptyTextEmbeddings(), PixelVisualEmbeddings())
    first = index.refresh()
    assert first["indexed"] == 2
    assert index.search("find the bicycle photograph", limit=2)[0]["name"] == "x_019.png"
    assert index.search("find a blue lake photograph", limit=2)[0]["name"] == "z_882.png"
    second = index.refresh()
    assert second["indexed"] == 0 and second["unchanged"] == 2


def test_visual_concepts_hydrate_after_restart(tmp_path: Path):
    image = tmp_path / "opaque.png"
    Image.new("RGB", (20, 20), "red").save(image)
    first = Index(tmp_path, EmptyTextEmbeddings(), PixelVisualEmbeddings())
    first.refresh()
    restarted_provider = PixelVisualEmbeddings()
    restarted_provider.clip_concepts = {}
    second = Index(tmp_path, EmptyTextEmbeddings(), restarted_provider)
    second.refresh()
    assert "red object" in restarted_provider.clip_concepts
