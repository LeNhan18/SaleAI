"""Encoder CPU local, tùy chọn; không log đầu vào, không tự tải model."""

from collections.abc import Sequence
from threading import Lock
from typing import Any

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
_lock = Lock()
_model: Any = None
_failed = False


def encode(texts: Sequence[str]) -> list[list[float]] | None:
    global _model, _failed
    with _lock:
        if _failed:
            return None
        try:
            if _model is None:
                from sentence_transformers import SentenceTransformer

                _model = SentenceTransformer(MODEL_NAME, device="cpu", local_files_only=True, trust_remote_code=False)
            vectors = _model.encode(
                list(texts), convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False, device="cpu"
            )
            return [[float(value) for value in vector] for vector in vectors]
        except Exception:
            _failed = True
            return None
