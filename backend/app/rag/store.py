"""Vector stores for the RAG chunks.

- MemoryStore: numpy cosine + BM25 in pure Python. Saved to a folder
  (manifest.json + chunks.jsonl + vectors.npy). Good up to ~100k chunks.
- PgVectorStore: Postgres + pgvector (DATABASE_URL), HNSW index for the
  vectors and Postgres full-text (tsvector) for the lexical channel.

Every store remembers which embedding model built it (`model_key`). Vectors
from another model are never compared: search falls back to lexical only.
"""

import json
import logging
import os
import re
from pathlib import Path
from typing import Protocol

import numpy as np

from app.rag.bm25 import BM25, WORD, fold, is_stopword
from app.rag.chunk import Chunk

log = logging.getLogger(__name__)

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
PG_DIMS = 1536  # must match vector(1536) in schema.sql

Hit = tuple[Chunk, float]


class VectorStore(Protocol):
    async def init(self) -> None: ...
    async def close(self) -> None: ...
    async def count(self) -> int: ...
    async def model_key(self) -> str | None: ...
    async def upsert(self, chunks: list[Chunk], vectors: list[np.ndarray], model_key: str) -> None: ...
    async def delete_doc(self, doc_id: str) -> None: ...
    async def clear(self) -> None: ...
    async def vector_search(self, qvec: np.ndarray, n: int, model_key: str) -> list[Hit]: ...
    async def lexical_search(self, query: str, n: int) -> list[Hit]: ...
    async def code_search(self, codes: list[str], n: int) -> list[Hit]: ...


def lexical_text(c: Chunk) -> str:
    return f"{c.title}\n{c.section_label}\n{c.text}"


# ---------------------------------------------------------------------------
# MemoryStore
# ---------------------------------------------------------------------------


class MemoryStore:
    def __init__(self) -> None:
        self._chunks: dict[str, Chunk] = {}
        self._vectors: dict[str, np.ndarray] = {}
        self._model_key: str | None = None
        self._ids: list[str] = []
        self._matrix: np.ndarray | None = None
        self._bm25: BM25 | None = None

    # -- lifecycle --
    async def init(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def count(self) -> int:
        return len(self._chunks)

    async def model_key(self) -> str | None:
        return self._model_key

    def _dirty(self) -> None:
        self._matrix = None
        self._bm25 = None

    def _build(self) -> None:
        if self._matrix is not None:
            return
        self._ids = list(self._chunks)
        if self._ids:
            self._matrix = np.vstack([self._vectors[i] for i in self._ids]).astype(np.float32)
        else:
            self._matrix = np.zeros((0, 0), dtype=np.float32)
        self._bm25 = BM25([lexical_text(self._chunks[i]) for i in self._ids])

    # -- writes --
    async def upsert(self, chunks: list[Chunk], vectors: list[np.ndarray], model_key: str) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors differ in length")
        if self._chunks and self._model_key and self._model_key != model_key:
            raise ValueError(f"index built with {self._model_key!r}, not {model_key!r}: "
                             "re-ingest with --reset")
        dims = {v.shape[0] for v in self._vectors.values()} | {np.asarray(v).shape[0] for v in vectors}
        if len(dims) > 1:
            raise ValueError(f"mixed embedding sizes in one index: {sorted(dims)}")
        self._model_key = model_key
        for c, v in zip(chunks, vectors):
            self._chunks[c.chunk_id] = c
            self._vectors[c.chunk_id] = np.asarray(v, dtype=np.float32)
        self._dirty()

    async def delete_doc(self, doc_id: str) -> None:
        for cid in [cid for cid, c in self._chunks.items() if c.doc_id == doc_id]:
            del self._chunks[cid]
            del self._vectors[cid]
        self._dirty()

    async def clear(self) -> None:
        self._chunks.clear()
        self._vectors.clear()
        self._model_key = None
        self._dirty()

    # -- reads --
    async def vector_search(self, qvec: np.ndarray, n: int, model_key: str) -> list[Hit]:
        if not self._chunks or model_key != self._model_key:
            return []
        self._build()
        if self._matrix.shape[1] != qvec.shape[0]:
            log.warning("query vector has %d dims, index has %d", qvec.shape[0], self._matrix.shape[1])
            return []
        sims = self._matrix @ qvec.astype(np.float32)
        order = np.argsort(-sims)[:n]
        return [(self._chunks[self._ids[i]], float(sims[i])) for i in order]

    async def lexical_search(self, query: str, n: int) -> list[Hit]:
        if not self._chunks:
            return []
        self._build()
        return [(self._chunks[self._ids[i]], s) for i, s in self._bm25.top(query, n)]

    async def code_search(self, codes: list[str], n: int) -> list[Hit]:
        """Chunks that contain a code literally (case/accent-insensitive)."""
        wanted = [fold(c) for c in codes if c]
        if not wanted:
            return []
        hits: list[Hit] = []
        for c in self._chunks.values():
            text = fold(lexical_text(c))
            found = sum(1 for w in wanted if _contains_code(text, w))
            if found:
                hits.append((c, float(found)))
        hits.sort(key=lambda h: -h[1])
        return hits[:n]

    # -- persistence --
    def save(self, folder: Path | str) -> None:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        ids = list(self._chunks)
        dims = int(self._vectors[ids[0]].shape[0]) if ids else 0
        matrix = np.vstack([self._vectors[i] for i in ids]) if ids else np.zeros((0, 0), np.float32)
        np.save(folder / "vectors.npy", matrix.astype(np.float32), allow_pickle=False)
        with open(folder / "chunks.jsonl", "w", encoding="utf-8") as fh:
            for i in ids:
                fh.write(json.dumps(self._chunks[i].to_dict(), ensure_ascii=False) + "\n")
        manifest = {"model_key": self._model_key, "dims": dims, "n_chunks": len(ids),
                    "n_docs": len({c.doc_id for c in self._chunks.values()})}
        # manifest last: its presence/mtime means "index complete"
        tmp = folder / "manifest.json.tmp"
        tmp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        os.replace(tmp, folder / "manifest.json")

    @classmethod
    def load(cls, folder: Path | str) -> "MemoryStore":
        """Load a saved index. Refuses it (ValueError) if the files disagree."""
        folder = Path(folder)
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        matrix = np.load(folder / "vectors.npy", allow_pickle=False)
        with open(folder / "chunks.jsonl", encoding="utf-8") as fh:
            chunks = [Chunk.from_dict(json.loads(line)) for line in fh if line.strip()]
        if len(chunks) != manifest["n_chunks"] or (chunks and matrix.shape != (len(chunks), manifest["dims"])):
            raise ValueError(f"index at {folder} is inconsistent: manifest={manifest}, "
                             f"chunks={len(chunks)}, matrix={matrix.shape}")
        store = cls()
        store._model_key = manifest.get("model_key")
        for c, v in zip(chunks, matrix):
            store._chunks[c.chunk_id] = c
            store._vectors[c.chunk_id] = v.astype(np.float32)
        return store


def _contains_code(folded_text: str, folded_code: str) -> bool:
    # whole-code match: 'art 15' must not match 'art 150'
    pattern = r"(?<![\w])" + re.escape(folded_code) + r"(?![\w])"
    return re.search(pattern, folded_text) is not None


# ---------------------------------------------------------------------------
# PgVectorStore
# ---------------------------------------------------------------------------


def _vec_literal(vec: np.ndarray) -> str:
    return "[" + ",".join(f"{float(x):.7g}" for x in vec) + "]"


_COLUMNS = "chunk_id, doc_id, source, title, section, page, part, parts, url, text, metadata"


def _row_to_chunk(row) -> Chunk:
    cid, doc_id, source, title, section, page, part, parts, url, text, metadata = row[:11]
    return Chunk(chunk_id=cid, doc_id=doc_id, source=source, title=title, text=text,
                 section=[s for s in section.split(" > ") if s] if section else [],
                 page=page, part=part, parts=parts, url=url,
                 metadata=metadata if isinstance(metadata, dict) else json.loads(metadata or "{}"))


def or_tsquery(query: str) -> str | None:
    """Safe 'a | b | c' for to_tsquery: only word tokens go through (accents kept:
    the 'portuguese' config stems but does not unaccent)."""
    terms = list(dict.fromkeys(t for t in WORD.findall(query.lower()) if not is_stopword(t)))
    return " | ".join(terms) if terms else None


class PgVectorStore:
    """One connection per operation (works with the Supabase pooler).

    For more traffic, swap in psycopg_pool.AsyncConnectionPool.
    """

    def __init__(self, url: str, *, ts_config: str = "portuguese"):
        self.url = url
        self.ts_config = ts_config  # must match schema.sql

    async def _connect(self):
        import psycopg

        return await psycopg.AsyncConnection.connect(self.url, autocommit=True, prepare_threshold=None)

    async def _fetch(self, sql: str, params: tuple = ()) -> list[tuple]:
        async with await self._connect() as conn:
            cur = await conn.execute(sql, params)
            return await cur.fetchall()

    async def init(self) -> None:
        sql = SCHEMA_PATH.read_text(encoding="utf-8")
        async with await self._connect() as conn:
            await conn.execute(sql)  # no params: multiple statements are allowed

    async def close(self) -> None:
        return None

    async def count(self) -> int:
        return int((await self._fetch("SELECT count(*) FROM rag_chunks"))[0][0])

    async def model_key(self) -> str | None:
        rows = await self._fetch("SELECT embedding_model FROM rag_chunks LIMIT 1")
        return rows[0][0] if rows else None

    async def upsert(self, chunks: list[Chunk], vectors: list[np.ndarray], model_key: str) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors differ in length")
        for v in vectors:
            if np.asarray(v).shape[0] != PG_DIMS:
                raise ValueError(f"embedding has {np.asarray(v).shape[0]} dims, the table expects {PG_DIMS} "
                                 "(fake embeddings do not fit: ingest into Postgres with a real key)")
        sql = (f"INSERT INTO rag_chunks ({_COLUMNS}, embedding_text, embedding_model, embedding) "
               "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s::vector) "
               "ON CONFLICT (chunk_id) DO UPDATE SET doc_id=EXCLUDED.doc_id, source=EXCLUDED.source, "
               "title=EXCLUDED.title, section=EXCLUDED.section, page=EXCLUDED.page, part=EXCLUDED.part, "
               "parts=EXCLUDED.parts, url=EXCLUDED.url, text=EXCLUDED.text, metadata=EXCLUDED.metadata, "
               "embedding_text=EXCLUDED.embedding_text, embedding_model=EXCLUDED.embedding_model, "
               "embedding=EXCLUDED.embedding")
        rows = [(c.chunk_id, c.doc_id, c.source, c.title, c.section_label, c.page, c.part, c.parts, c.url,
                 c.text, json.dumps(c.metadata, ensure_ascii=False), c.embedding_text, model_key,
                 _vec_literal(np.asarray(v))) for c, v in zip(chunks, vectors)]
        async with await self._connect() as conn:
            async with conn.cursor() as cur:
                await cur.executemany(sql, rows)

    async def delete_doc(self, doc_id: str) -> None:
        async with await self._connect() as conn:
            await conn.execute("DELETE FROM rag_chunks WHERE doc_id = %s", (doc_id,))

    async def clear(self) -> None:
        async with await self._connect() as conn:
            await conn.execute("DELETE FROM rag_chunks")

    async def vector_search(self, qvec: np.ndarray, n: int, model_key: str) -> list[Hit]:
        vec = _vec_literal(qvec)
        rows = await self._fetch(
            f"SELECT {_COLUMNS}, 1 - (embedding <=> %s::vector) AS sim FROM rag_chunks "
            "WHERE embedding_model = %s ORDER BY embedding <=> %s::vector LIMIT %s",
            (vec, model_key, vec, n))
        return [(_row_to_chunk(r), float(r[11])) for r in rows]

    async def lexical_search(self, query: str, n: int) -> list[Hit]:
        tsq = or_tsquery(query)
        if not tsq:
            return []
        rows = await self._fetch(
            f"SELECT {_COLUMNS}, ts_rank_cd(tsv, q) AS rank "
            f"FROM rag_chunks, to_tsquery('{self.ts_config}', %s) AS q "
            "WHERE tsv @@ q ORDER BY rank DESC LIMIT %s",
            (tsq, n))
        return [(_row_to_chunk(r), float(r[11])) for r in rows]

    async def code_search(self, codes: list[str], n: int) -> list[Hit]:
        codes = [c for c in codes if c]
        if not codes:
            return []
        hits: dict[str, Hit] = {}
        for code in codes:
            pattern = "%" + code.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            rows = await self._fetch(
                f"SELECT {_COLUMNS} FROM rag_chunks WHERE text ILIKE %s OR title ILIKE %s LIMIT %s",
                (pattern, pattern, n))
            for r in rows:
                c = _row_to_chunk(r)
                if _contains_code(fold(lexical_text(c)), fold(code)):
                    prev = hits.get(c.chunk_id)
                    hits[c.chunk_id] = (c, (prev[1] if prev else 0.0) + 1.0)
        return sorted(hits.values(), key=lambda h: -h[1])[:n]
