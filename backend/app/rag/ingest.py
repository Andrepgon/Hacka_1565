"""Index a folder of documents for search_docs.

    uv run python -m app.rag.ingest ../../docs           # add / update
    uv run python -m app.rag.ingest ../../docs --reset   # rebuild from scratch
    LLM_FAKE=1 uv run python -m app.rag.ingest docs/     # no key (fake vectors, memory index only)

Reads .md .markdown .txt .pdf .csv recursively. Where it writes:
- DATABASE_URL set   -> Postgres table rag_chunks (schema.sql, pgvector)
- otherwise          -> MemoryStore saved in RAG_INDEX_DIR (default backend/rag_index/),
                        which the running server reloads on the next search.
Re-ingesting a file replaces its chunks (ids come from the file path).
Embeddings are cached by content hash, so re-running only pays for what changed.
"""

import argparse
import asyncio
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path

from app.rag.chunk import Chunk, chunk_csv, chunk_markdown, chunk_pages
from app.rag.config import rag_config
from app.rag.embed import Embedder, EmbeddingCache
from app.rag.store import MemoryStore, PgVectorStore, VectorStore

log = logging.getLogger(__name__)

SUPPORTED = {".md", ".markdown", ".txt", ".pdf", ".csv"}


@dataclass
class IngestReport:
    files: int = 0
    chunks: int = 0
    skipped: list[str] = field(default_factory=list)  # "path: reason"

    def __str__(self) -> str:
        lines = [f"{self.files} arquivo(s), {self.chunks} trecho(s) indexados"]
        lines += [f"  pulado: {s}" for s in self.skipped]
        return "\n".join(lines)


def read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def read_pdf(path: Path) -> tuple[str | None, list[str]]:
    """(title from metadata, text per page). Scanned PDFs give empty pages (no OCR)."""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    title = None
    try:
        if reader.metadata and reader.metadata.title:
            title = reader.metadata.title.strip() or None
    except Exception:  # broken metadata is common; the file name is fine
        title = None
    return title, [(page.extract_text() or "") for page in reader.pages]


def chunk_file(path: Path, source: str, max_chars: int, overlap: int) -> list[Chunk]:
    suffix = path.suffix.lower()
    if suffix in (".md", ".markdown", ".txt"):
        return chunk_markdown(read_text(path), source, max_chars=max_chars, overlap=overlap)
    if suffix == ".csv":
        return chunk_csv(read_text(path), source, max_chars=max_chars)
    if suffix == ".pdf":
        title, pages = read_pdf(path)
        return chunk_pages(pages, source, title=title or path.stem, max_chars=max_chars, overlap=overlap)
    raise ValueError(f"unsupported file type: {suffix}")


def list_files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*")
                  if p.is_file() and p.suffix.lower() in SUPPORTED and not p.name.startswith("."))


async def ingest_folder(folder: Path | str, store: VectorStore, embedder: Embedder, *,
                        reset: bool = False, max_chars: int | None = None,
                        overlap: int | None = None) -> IngestReport:
    """Chunk, embed and upsert every supported file under folder."""
    cfg = rag_config()
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"folder not found: {folder}")
    max_chars = max_chars or cfg.chunk_chars
    overlap = cfg.overlap_chars if overlap is None else overlap

    await store.init()
    if reset:
        await store.clear()
    report = IngestReport()
    for path in list_files(folder):
        source = path.relative_to(folder).as_posix()
        try:
            chunks = chunk_file(path, source, max_chars, overlap)
        except Exception as exc:  # one bad file must not stop the rest
            report.skipped.append(f"{source}: {type(exc).__name__}: {exc}")
            continue
        if not chunks:
            report.skipped.append(f"{source}: no text (scanned PDF? empty file?)")
            continue
        vectors = await embedder.embed([c.embedding_text for c in chunks])
        await store.delete_doc(chunks[0].doc_id)
        await store.upsert(chunks, vectors, embedder.model_key)
        report.files += 1
        report.chunks += len(chunks)
        log.info("%s: %d chunk(s)", source, len(chunks))
    return report


async def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.rag.ingest", description=__doc__.split("\n\n")[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--reset", action="store_true", help="drop the current index first")
    parser.add_argument("--chunk-chars", type=int, default=None)
    parser.add_argument("--overlap", type=int, default=None)
    args = parser.parse_args(argv)

    from app.llm import make_llm, set_llm
    from app.settings import get_settings

    settings = get_settings()
    set_llm(make_llm(settings))
    cfg = rag_config()
    embedder = Embedder(cache=EmbeddingCache(cfg.cache_path))
    store: VectorStore = PgVectorStore(settings.database_url) if settings.database_url else MemoryStore()

    if isinstance(store, MemoryStore) and not args.reset and (cfg.index_dir / "manifest.json").exists():
        store = MemoryStore.load(cfg.index_dir)  # add to the existing index

    report = await ingest_folder(args.folder, store, embedder, reset=args.reset,
                                 max_chars=args.chunk_chars, overlap=args.overlap)
    if isinstance(store, MemoryStore):
        store.save(cfg.index_dir)
        where = cfg.index_dir
    else:
        where = "Postgres (rag_chunks)"
    print(report)
    print(f"modelo de embedding: {embedder.model_key} | destino: {where} | chamadas: {embedder.calls}")
    return 0 if report.files else 1


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if sys.platform == "win32":  # psycopg async needs the selector loop on Windows
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(asyncio.run(_main()))


if __name__ == "__main__":
    main()
