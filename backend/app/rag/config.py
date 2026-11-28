"""RAG knobs, read from optional env vars (none is required).

Lookup order per name: the process environment, then backend/.env, then the
.env one level above backend/ (the same files Settings reads, same priority).

| Env var              | Default                    | Meaning                                      |
|----------------------|----------------------------|----------------------------------------------|
| RAG_INDEX_DIR        | backend/rag_index          | where MemoryStore saves/loads the index      |
| RAG_CACHE_PATH       | backend/data/rag_cache.sqlite | embedding cache (sha256 of model + text)  |
| RAG_CHUNK_CHARS      | 1600                       | max characters per chunk (~400 tokens)       |
| RAG_OVERLAP_CHARS    | 200                        | overlap carried into the next part           |
| RAG_MIN_SIMILARITY   | 0.2                        | cosine below this does not enter the vector list |
| RAG_POOL             | 30                         | candidates per channel before fusion         |

Calibrate RAG_MIN_SIMILARITY with real questions: it depends on the model.
"""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parents[2]
# Later file wins, like Settings. Tests set this to () so a local .env cannot leak in.
ENV_FILES: tuple[Path, ...] = (BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env")


@lru_cache
def _dotenv(paths: tuple[Path, ...]) -> dict[str, str]:
    """Values from the .env files (read once per process, like Settings)."""
    merged: dict[str, str] = {}
    for path in paths:
        if path.is_file():
            merged.update({k: v for k, v in dotenv_values(path).items() if v is not None})
    return merged


def _env(name: str, default: str, files: dict[str, str] | None = None) -> str:
    value = os.environ.get(name, "").strip() or (files or {}).get(name, "").strip()
    return value or default


@dataclass(frozen=True)
class RagConfig:
    index_dir: Path
    cache_path: Path
    chunk_chars: int
    overlap_chars: int
    min_similarity: float
    pool: int


def rag_config() -> RagConfig:
    files = _dotenv(ENV_FILES)
    return RagConfig(
        index_dir=Path(_env("RAG_INDEX_DIR", str(BACKEND_DIR / "rag_index"), files)),
        cache_path=Path(_env("RAG_CACHE_PATH", str(BACKEND_DIR / "data" / "rag_cache.sqlite"), files)),
        chunk_chars=int(_env("RAG_CHUNK_CHARS", "1600", files)),
        overlap_chars=int(_env("RAG_OVERLAP_CHARS", "200", files)),
        min_similarity=float(_env("RAG_MIN_SIMILARITY", "0.2", files)),
        pool=int(_env("RAG_POOL", "30", files)),
    )
