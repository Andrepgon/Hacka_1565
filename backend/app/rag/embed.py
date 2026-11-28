"""Embeddings with a content-hash cache, in batches.

All calls go through `app.llm.embed_texts` (MODEL_EMBEDDINGS; deterministic
fake vectors with LLM_FAKE=1). Tests inject their own `embed_fn`.

The cache key is sha256(model_key + text): change the model or the text
(including its context lines) and the vector is recomputed. Fake and real
vectors never mix because the fake model key starts with "fake:".
"""

import asyncio
import hashlib
import logging
import sqlite3
from pathlib import Path
from typing import Awaitable, Callable

import numpy as np

log = logging.getLogger(__name__)

EmbedFn = Callable[[list[str]], Awaitable[list[list[float]]]]


def normalize(vec) -> np.ndarray:
    v = np.asarray(vec, dtype=np.float32)
    norm = float(np.linalg.norm(v))
    return v / norm if norm > 0 else v


def cache_key(model_key: str, text: str) -> str:
    return hashlib.sha256(f"{model_key}\n{text}".encode("utf-8")).hexdigest()


class EmbeddingCache:
    """Tiny SQLite key -> float32 bytes. path=None keeps it in memory."""

    def __init__(self, path: Path | str | None = None):
        target = ":memory:"
        if path is not None:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            target = str(path)
        self._db = sqlite3.connect(target, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS emb (key TEXT PRIMARY KEY, dims INT, vec BLOB)")
        self._db.commit()

    def get_many(self, keys: list[str]) -> dict[str, np.ndarray]:
        found: dict[str, np.ndarray] = {}
        for i in range(0, len(keys), 500):  # SQLite variable limit
            batch = keys[i:i + 500]
            marks = ",".join("?" * len(batch))
            for key, _dims, blob in self._db.execute(
                    f"SELECT key, dims, vec FROM emb WHERE key IN ({marks})", batch):
                found[key] = np.frombuffer(blob, dtype=np.float32).copy()
        return found

    def put_many(self, items: dict[str, np.ndarray]) -> None:
        self._db.executemany("INSERT OR REPLACE INTO emb (key, dims, vec) VALUES (?, ?, ?)",
                             [(k, int(v.shape[0]), v.astype(np.float32).tobytes()) for k, v in items.items()])
        self._db.commit()

    def close(self) -> None:
        self._db.close()


def default_model_key() -> str:
    """'<embeddings model>' or 'fake:<model>' when the app runs the fake provider."""
    from app.llm import FakeProvider, get_llm, parse_cascade

    llm = get_llm()
    model = parse_cascade(llm.settings.cascade_for("embeddings"), "embeddings")[0]
    return f"fake:{model}" if isinstance(llm.provider, FakeProvider) else model


async def _default_embed_fn(texts: list[str]) -> list[list[float]]:
    from app.llm import embed_texts

    return await embed_texts(texts)


class Embedder:
    """embed(texts) -> L2-normalized float32 vectors, cached and batched."""

    def __init__(self, embed_fn: EmbedFn | None = None, *, model_key: str | None = None,
                 cache: EmbeddingCache | None = None, batch_size: int = 64):
        self._embed_fn = embed_fn or _default_embed_fn
        self._model_key = model_key
        self.cache = cache
        self.batch_size = batch_size
        self.calls = 0  # number of provider calls (handy in tests)

    @property
    def model_key(self) -> str:
        if self._model_key is None:
            self._model_key = default_model_key()
        return self._model_key

    async def embed(self, texts: list[str]) -> list[np.ndarray]:
        if not texts:
            return []
        keys = [cache_key(self.model_key, t) for t in texts]
        known = self.cache.get_many(list(dict.fromkeys(keys))) if self.cache else {}
        missing: dict[str, str] = {}
        for key, text in zip(keys, texts):
            if key not in known:
                missing.setdefault(key, text)
        if missing:
            todo = list(missing.items())
            fresh: dict[str, np.ndarray] = {}
            for i in range(0, len(todo), self.batch_size):
                batch = todo[i:i + self.batch_size]
                self.calls += 1
                vectors = await self._embed_fn([t for _, t in batch])
                if len(vectors) != len(batch):
                    raise RuntimeError(f"embeddings: asked {len(batch)}, got {len(vectors)}")
                for (key, _), vec in zip(batch, vectors):
                    fresh[key] = normalize(vec)
            if self.cache:
                await asyncio.to_thread(self.cache.put_many, fresh)
            known.update(fresh)
            log.info("embedded %d new text(s), %d reused", len(fresh), len(texts) - len(fresh))
        return [known[k] for k in keys]

    async def embed_one(self, text: str) -> np.ndarray:
        return (await self.embed([text]))[0]
