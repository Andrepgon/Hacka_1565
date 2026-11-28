"""Hybrid search: vector + BM25 (+ exact codes), fused with Reciprocal Rank Fusion.

    hits = await hybrid_search("qual o horário da coleta seletiva?", k=5)

Contract used by tools/builtin.py (search_docs). Each hit is a dict with:
    title, snippet, text, url, score, chunk_id, doc_id, source, section, page, channels

Why three lists:
- vector finds paraphrases; it misses codes and exact numbers;
- BM25 (or Postgres full-text) finds exact words; it misses synonyms;
- the code list rescues chunks that contain a code typed by the user
  ('ABC-123', '12.3', '2024/001') even when both other channels rank them low.

RRF only uses positions (score = sum of 1/(60 + rank)), so the channels'
different score scales never need calibration. If the embeddings fail (no
key, provider down) or the index was built with another model, the search
degrades to lexical only instead of failing.
"""

import asyncio
import logging
import re
from pathlib import Path

from app.rag.chunk import Chunk
from app.rag.config import rag_config
from app.rag.embed import Embedder, EmbeddingCache
from app.rag.store import MemoryStore, PgVectorStore, VectorStore

log = logging.getLogger(__name__)

RRF_K = 60

# Codes: 'ABC-123', '12.3', '2024/001', 'A12B', long numbers (protocols, zip codes)
_CODE_SEP = re.compile(r"\b[\w]+(?:[-./][\w]+)+\b")
_ALNUM = re.compile(r"\b(?=\w*\d)(?=\w*[^\W\d_])\w{3,}\b")
_LONG_NUMBER = re.compile(r"\b\d{5,}\b")


def extract_codes(query: str) -> list[str]:
    found: list[str] = []
    for m in _CODE_SEP.finditer(query):
        if any(ch.isdigit() for ch in m.group()):
            found.append(m.group())
    found += _ALNUM.findall(query)
    found += _LONG_NUMBER.findall(query)
    return list(dict.fromkeys(found))


def rrf(rankings: list[list[str]], k: int = RRF_K) -> dict[str, float]:
    """Reciprocal Rank Fusion: id -> sum over lists of 1/(k + position)."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for pos, item in enumerate(dict.fromkeys(ranking), 1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + pos)
    return scores


def to_hit(chunk: Chunk, score: float, channels: list[str], snippet_chars: int = 300) -> dict:
    snippet = chunk.text if len(chunk.text) <= snippet_chars else chunk.text[:snippet_chars].rsplit(" ", 1)[0] + "…"
    return {
        "title": chunk.display_title,
        "snippet": snippet,
        "text": chunk.text,
        "url": chunk.url,
        "score": round(score, 6),
        "chunk_id": chunk.chunk_id,
        "doc_id": chunk.doc_id,
        "source": chunk.source,
        "section": chunk.section_label,
        "page": chunk.page,
        "channels": channels,
    }


# ---------------------------------------------------------------------------
# Default store / embedder (overridable: tests and custom setups call set_*)
# ---------------------------------------------------------------------------

_store_override: VectorStore | None = None
_embedder_override: Embedder | None = None
_pg_stores: dict[str, PgVectorStore] = {}
_pg_ready: set[str] = set()
_memory: dict[str, tuple[float, MemoryStore]] = {}  # index dir -> (manifest mtime, store)
_default_embedder: Embedder | None = None
_lock = asyncio.Lock()


def set_store(store: VectorStore | None) -> None:
    """Use this store for every search (None = back to the default)."""
    global _store_override
    _store_override = store


def set_embedder(embedder: Embedder | None) -> None:
    global _embedder_override
    _embedder_override = embedder


def _database_url() -> str:
    try:
        from app.llm import get_llm

        return get_llm().settings.database_url  # the settings the app was built with
    except RuntimeError:
        from app.settings import get_settings

        return get_settings().database_url


def _memory_store(index_dir: Path) -> MemoryStore:
    """Load the saved index; reload when ingest rewrites it (manifest mtime)."""
    manifest = index_dir / "manifest.json"
    key = str(index_dir)
    if not manifest.exists():
        if key not in _memory:
            _memory[key] = (0.0, MemoryStore())
        return _memory[key][1]
    mtime = manifest.stat().st_mtime
    cached = _memory.get(key)
    if cached is None or cached[0] != mtime:
        try:
            store = MemoryStore.load(index_dir)
            log.info("RAG index loaded from %s", index_dir)
        except (ValueError, OSError, KeyError) as exc:
            log.error("RAG index at %s refused: %s", index_dir, exc)
            store = MemoryStore()
        _memory[key] = (mtime, store)
    return _memory[key][1]


async def get_store() -> VectorStore:
    if _store_override is not None:
        return _store_override
    url = _database_url()
    if url:
        store = _pg_stores.setdefault(url, PgVectorStore(url))
        if url not in _pg_ready:
            async with _lock:
                if url not in _pg_ready:
                    await store.init()
                    _pg_ready.add(url)
        return store
    return _memory_store(rag_config().index_dir)


def get_embedder() -> Embedder:
    global _default_embedder
    if _embedder_override is not None:
        return _embedder_override
    if _default_embedder is None:
        _default_embedder = Embedder(cache=EmbeddingCache(rag_config().cache_path))
    return _default_embedder


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------


async def _vector_ranking(store: VectorStore, embedder: Embedder, query: str, pool: int,
                          min_similarity: float) -> tuple[list[tuple[Chunk, float]], bool]:
    """(hits, used). used=False when the vector channel was skipped."""
    try:
        index_model = await store.model_key()
        if index_model is not None and index_model != embedder.model_key:
            log.warning("RAG index built with %r, embedder is %r: lexical only (re-ingest to fix)",
                        index_model, embedder.model_key)
            return [], False
        qvec = await embedder.embed_one(query)
    except Exception as exc:  # no key, provider down... keep the lexical channel
        log.warning("RAG vector channel skipped: %s: %s", type(exc).__name__, exc)
        return [], False
    hits = await store.vector_search(qvec, pool, embedder.model_key)
    return [(c, s) for c, s in hits if s >= min_similarity], True


async def hybrid_search(query: str, k: int = 5, *, store: VectorStore | None = None,
                        embedder: Embedder | None = None, pool: int | None = None,
                        min_similarity: float | None = None, rescue_codes: bool = True) -> list[dict]:
    """Top-k chunks for the query (empty list when nothing matches)."""
    query = (query or "").strip()
    if not query or k <= 0:
        return []
    cfg = rag_config()
    store = store or await get_store()
    if await store.count() == 0:
        return []
    embedder = embedder or get_embedder()
    pool = pool or max(cfg.pool, k)
    min_similarity = cfg.min_similarity if min_similarity is None else min_similarity

    codes = extract_codes(query) if rescue_codes else []
    vector_hits, _ = await _vector_ranking(store, embedder, query, pool, min_similarity)
    lexical_hits = await store.lexical_search(query, pool)
    code_hits = await store.code_search(codes, pool) if codes else []

    channels = {"vector": vector_hits, "lexical": lexical_hits, "code": code_hits}
    by_id: dict[str, Chunk] = {}
    found_in: dict[str, list[str]] = {}
    rankings = []
    for name, hits in channels.items():
        ranking = []
        for chunk, _score in hits:
            by_id.setdefault(chunk.chunk_id, chunk)
            found_in.setdefault(chunk.chunk_id, []).append(name)
            ranking.append(chunk.chunk_id)
        rankings.append(ranking)

    fused = rrf(rankings)
    best = sorted(fused, key=lambda cid: (-fused[cid], cid))[:k]
    return [to_hit(by_id[cid], fused[cid], found_in[cid]) for cid in best]
