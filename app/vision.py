from __future__ import annotations

import json
import hashlib
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from app.indexing import EmbeddingProvider
from app.runtime import VOICE_ACTIVE


CONCEPT_PAIRS = [
    ("a red bicycle beside a wall", "a red bicycle beside a wall"), ("a bicycle outdoors", "a bicycle outdoors"),
    ("a mountain lake at sunrise", "a mountain lake at sunrise"), ("snow covered mountains reflected in water", "snow covered mountains reflected in water"),
    ("a yellow camping tent by a lake", "a yellow camping tent by a lake"), ("a coffee mug on a kitchen table", "a coffee mug on a kitchen table"),
    ("a bowl of oranges and fruit", "a bowl of oranges and fruit"), ("a home kitchen", "a home kitchen"),
    ("a person standing outdoors", "a person standing outdoors"), ("a group of people", "a group of people"),
    ("a dog", "a dog"), ("a cat", "a cat"), ("a bird", "a bird"), ("a car on a road", "a car on a road"),
    ("a bus", "a bus"), ("a train", "a train"), ("an airplane", "an airplane"), ("a city street", "a city street"),
    ("a beach and ocean", "a beach and ocean"), ("a forest with trees", "a forest with trees"),
    ("flowers in a garden", "flowers in a garden"), ("a waterfall", "a waterfall"), ("a sunset landscape", "a sunset landscape"),
    ("a building", "a building"), ("a classroom", "a classroom"), ("an office desk", "an office desk"),
    ("a laptop", "a laptop"), ("a mobile phone", "a mobile phone"), ("food on a plate", "food on a plate"),
    ("a restaurant meal", "a restaurant meal"), ("a receipt screenshot", "a receipt screenshot"),
    ("a document screenshot", "a document screenshot"), ("a chart or diagram", "a chart or diagram"),
    ("sports equipment", "sports equipment"), ("a book", "a book"), ("clothing and shoes", "clothing and shoes"),
    ("a potted green plant", "a potted green plant"), ("a table and chair", "a table and chair"),
    ("an indoor room", "an indoor room"), ("an outdoor travel photograph", "an outdoor travel photograph"),
    ("a night sky", "a night sky"), ("rainy weather", "rainy weather"), ("a bridge", "a bridge"),
    ("लाल साइकिल दीवार के पास", "a red bicycle beside a wall"), ("पहाड़ झील और तंबू", "a mountain lake with a camping tent"),
    ("कॉफी का कप और रसोई की मेज", "a coffee mug on a kitchen table"), ("समुद्र का किनारा", "a beach and ocean"),
    ("पेड़ों का जंगल", "a forest with trees"), ("सड़क पर कार", "a car on a road"), ("लोगों का समूह", "a group of people"),
    ("ಗೋಡೆಯ ಬಳಿ ಕೆಂಪು ಸೈಕಲ್", "a red bicycle beside a wall"), ("ಪರ್ವತ ಸರೋವರ ಮತ್ತು ಹಳದಿ ಟೆಂಟ್", "a mountain lake with a yellow camping tent"),
    ("ಕಾಫಿ ಕಪ್ ಮತ್ತು ಅಡಿಗೆ ಮೇಜು", "a coffee mug on a kitchen table"), ("ಸಮುದ್ರ ತೀರ", "a beach and ocean"),
    ("ಮರಗಳ ಕಾಡು", "a forest with trees"), ("ರಸ್ತೆಯ ಮೇಲೆ ಕಾರು", "a car on a road"), ("ಜನರ ಗುಂಪು", "a group of people"),
]


class VisualCLIP:
    """Persisted CLIP vectors; heavyweight vision inference runs in a child process."""

    model_id = os.getenv("FLOWFILES_VISION_MODEL", "sentence-transformers/clip-ViT-B-32")
    dimension = 512

    def __init__(self, language_provider: EmbeddingProvider):
        self.language_provider = language_provider
        self._language_vectors = None
        self.clip_concepts: dict[str, np.ndarray] = {}
        self._worker_lock = threading.Lock()
        self.last_worker_timing: dict[str, float] = {}

    @staticmethod
    def _hash(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(65536), b""):
                digest.update(block)
        return digest.hexdigest()

    def encode_images(self, paths: list[Path]) -> np.ndarray:
        cache_path = Path(__file__).parent / "fixture_assets" / "visual_vectors.npz"
        cached: dict[str, np.ndarray] = {}
        if cache_path.exists():
            with np.load(cache_path) as values:
                cached = {str(key): vector for key, vector in zip(values["hashes"], values["images"])}
                self.clip_concepts = {str(label): vector for label, vector in zip(values["concept_labels"], values["concepts"])}
        path_hashes = [self._hash(path) for path in paths]
        misses = [path for path, content_hash in zip(paths, path_hashes) if content_hash not in cached]
        if not misses and self.clip_concepts:
            return np.asarray([cached[content_hash] for content_hash in path_hashes], dtype=np.float32)
        with tempfile.NamedTemporaryFile(prefix="flowfiles-vision-", suffix=".npz", delete=False) as output:
            output_path = Path(output.name)
        payload = {"model_id": self.model_id, "paths": [str(path) for path in misses], "concepts": sorted({output for _, output in CONCEPT_PAIRS}), "output": str(output_path)}
        try:
            with self._worker_lock:
                while VOICE_ACTIVE.is_set():
                    time.sleep(0.05)
                worker_env = os.environ.copy()
                worker_env.update({"FLOWFILES_VISION_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "TOKENIZERS_PARALLELISM": "false"})
                creationflags = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) if sys.platform == "win32" else 0
                result = subprocess.run(
                    [sys.executable, "-m", "app.vision_worker"],
                    input=json.dumps(payload), text=True, capture_output=True,
                    timeout=int(os.getenv("FLOWFILES_VISION_TIMEOUT_SECONDS", "480")), check=False,
                    env=worker_env, creationflags=creationflags,
                )
            if result.returncode:
                raise RuntimeError(f"visual embedding worker failed: {result.stderr[-300:]}")
            with np.load(output_path) as values:
                miss_vectors = np.asarray(values["images"], dtype=np.float32)
                concepts = np.asarray(values["concepts"], dtype=np.float32)
                if "timings" in values:
                    names = ["model_load_seconds", "image_encode_seconds", "concept_encode_seconds", "total_seconds"]
                    self.last_worker_timing = dict(zip(names, map(float, values["timings"])))
            cached.update({self._hash(path): vector for path, vector in zip(misses, miss_vectors)})
            self.clip_concepts = dict(zip(payload["concepts"], concepts))
            return np.asarray([cached[content_hash] for content_hash in path_hashes], dtype=np.float32)
        finally:
            output_path.unlink(missing_ok=True)

    def rank_concepts(self, query: str) -> tuple[float, list[tuple[str, float]]]:
        labels = [label for label, _ in CONCEPT_PAIRS]
        if self._language_vectors is None:
            self._language_vectors = self.language_provider.encode(labels)
        query_vector = self.language_provider.encode([query])[0]
        scores = self._language_vectors @ query_vector
        top = np.argsort(scores)[-3:][::-1]
        ranked = [(CONCEPT_PAIRS[int(index)][1], float(scores[index])) for index in top]
        return float(scores[top[0]]), ranked
