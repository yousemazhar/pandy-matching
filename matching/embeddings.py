"""Embedding encoder with on-disk cache and graceful fallback.

If `sentence-transformers` (and its torch dep) is not installed, or model
download fails, `Encoder.available()` returns False and callers fall back to
the pure-baseline scoring path.

Cache: a dict[hash(text) -> vector] persisted to a single .npz file. Hashing
the text means a rerun with unchanged inputs is byte-identical and fast.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from typing import Iterable

import numpy as np

from app.config import EMBEDDING_CACHE_FILE, EMBEDDING_MODEL


def _hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


class Encoder:
    """Lazy-loaded sentence-transformers encoder with persistent cache."""

    def __init__(self, model_name: str = EMBEDDING_MODEL, cache_path: Path = EMBEDDING_CACHE_FILE):
        self.model_name = model_name
        self.cache_path = cache_path
        self._model = None
        self._available: bool | None = None
        self._cache: dict[str, np.ndarray] = {}
        self._cache_dirty = False
        self._load_cache()

    def _load_cache(self) -> None:
        if not self.cache_path.exists():
            return
        try:
            data = np.load(self.cache_path, allow_pickle=False)
            for key in data.files:
                self._cache[key] = data[key]
        except Exception as e:  # noqa: BLE001
            print(f"[warn] could not read embedding cache ({e}); starting fresh", file=sys.stderr)

    def _save_cache(self) -> None:
        if not self._cache_dirty:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(self.cache_path, **self._cache)
        self._cache_dirty = False

    def available(self) -> bool:
        if self._available is not None:
            return self._available
        try:
            from sentence_transformers import SentenceTransformer  # noqa: F401
            self._available = True
        except Exception as e:  # noqa: BLE001
            print(
                f"[warn] sentence-transformers unavailable ({e.__class__.__name__}); "
                "falling back to baseline-only scoring",
                file=sys.stderr,
            )
            self._available = False
        return self._available

    def _ensure_model(self):
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        except Exception as e:  # noqa: BLE001
            print(f"[warn] failed to load embedding model: {e}", file=sys.stderr)
            self._available = False
            self._model = None
        return self._model

    def encode(self, texts: Iterable[str]) -> np.ndarray | None:
        """Encode a list of texts to a 2D array of unit-norm vectors.

        Returns None if embeddings are unavailable.
        """
        if not self.available():
            return None
        texts = list(texts)
        keys = [_hash(t) for t in texts]
        missing_idx = [i for i, k in enumerate(keys) if k not in self._cache]
        if missing_idx:
            model = self._ensure_model()
            if model is None:
                return None
            to_encode = [texts[i] for i in missing_idx]
            new_vecs = model.encode(to_encode, normalize_embeddings=True, show_progress_bar=False)
            for i, vec in zip(missing_idx, new_vecs):
                self._cache[keys[i]] = np.asarray(vec, dtype=np.float32)
            self._cache_dirty = True
            self._save_cache()
        out = np.stack([self._cache[k] for k in keys], axis=0)
        return out


def cosine_to_unit(sim: float) -> float:
    """Map cosine similarity in [-1, 1] to [0, 1] with deterministic clipping."""
    return float(max(0.0, min(1.0, (sim + 1.0) / 2.0)))
