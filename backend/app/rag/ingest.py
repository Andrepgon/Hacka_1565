"""Indexa uma pasta de documentos para a ferramenta search_docs.

    uv run python -m app.rag.ingest ../../docs           # acrescenta / atualiza
    uv run python -m app.rag.ingest ../../docs --reset   # reconstrói do zero
    LLM_FAKE=1 uv run python -m app.rag.ingest docs/     # sem chave (vetores falsos, só índice em memória)

Lê .md .markdown .txt .pdf .csv recursivamente. Pula os arquivos cujo nome começa com ".";
arquivos dentro de pastas cujo nome começa com "." entram.
Onde grava:
- com DATABASE_URL -> tabela rag_chunks do Postgres (schema.sql, pgvector)
- sem DATABASE_URL -> MemoryStore salvo em RAG_INDEX_DIR (padrão backend/rag_index/),
                      que o servidor em execução recarrega na próxima busca.
Reingerir um arquivo substitui os trechos dele (os ids vêm do caminho do arquivo).
Os embeddings ficam em cache pelo hash do conteúdo, então rodar de novo só paga o que mudou.
Vetores falsos têm 64 dimensões e não cabem na tabela do Postgres (1536): o upsert recusa.

Só roda à mão: o deploy (deploy/Dockerfile) não chama esta CLI.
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
    """Resumo de uma ingestão.

    Attributes:
        files: Arquivos indexados com pelo menos um trecho.
        chunks: Total de trechos gravados.
        skipped: Arquivos pulados, cada um como "caminho: motivo".
    """

    files: int = 0
    chunks: int = 0
    skipped: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        """Texto impresso pela CLI: a contagem e uma linha "pulado: ..." por arquivo pulado."""
        lines = [f"{self.files} arquivo(s), {self.chunks} trecho(s) indexados"]
        lines += [f"  pulado: {s}" for s in self.skipped]
        return "\n".join(lines)


def read_text(path: Path) -> str:
    """Lê um arquivo de texto tentando UTF-8 (com ou sem BOM), depois cp1252, depois latin-1.

    Returns:
        O conteúdo. Como latin-1 decodifica qualquer sequência de bytes, a leitura final
        (UTF-8 trocando bytes inválidos pelo caractere de substituição) não chega a ser usada.
    """
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def read_pdf(path: Path) -> tuple[str | None, list[str]]:
    """Extrai o título e o texto de cada página de um PDF com pypdf.

    Não há OCR (reconhecimento de texto em imagem): PDF escaneado dá páginas vazias.

    Returns:
        Tupla (título dos metadados do PDF ou None, lista com o texto de cada página na
        ordem). Página sem texto vira texto vazio.
    """
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    title = None
    try:
        if reader.metadata and reader.metadata.title:
            title = reader.metadata.title.strip() or None
    # Metadados quebrados são comuns em PDF; sem título, quem chama usa o nome do arquivo.
    except Exception:
        title = None
    return title, [(page.extract_text() or "") for page in reader.pages]


def chunk_file(path: Path, source: str, max_chars: int, overlap: int) -> list[Chunk]:
    """Lê um arquivo e o corta em trechos com o cortador do tipo dele.

    .md, .markdown e .txt vão para ``chunk_markdown``; .csv para ``chunk_csv`` (sem
    sobreposição); .pdf para ``chunk_pages``, com o título dos metadados ou o nome do arquivo.

    Args:
        path: Arquivo a ler.
        source: Caminho relativo à pasta ingerida, gravado nos trechos e base do doc_id.
        max_chars: Tamanho máximo de cada trecho, em caracteres.
        overlap: Sobreposição entre partes, em caracteres.

    Returns:
        Os trechos do arquivo; lista vazia se ele não tiver texto.

    Raises:
        ValueError: Se a extensão não for suportada.
    """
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
    """Lista, em ordem alfabética de caminho, os arquivos suportados da pasta e subpastas.

    Pula só os arquivos cujo nome começa com "."; pastas com nome começando com "." não
    são puladas.
    """
    return sorted(p for p in folder.rglob("*")
                  if p.is_file() and p.suffix.lower() in SUPPORTED and not p.name.startswith("."))


async def ingest_folder(folder: Path | str, store: VectorStore, embedder: Embedder, *,
                        reset: bool = False, max_chars: int | None = None,
                        overlap: int | None = None) -> IngestReport:
    """Corta, gera embeddings e grava no armazém cada arquivo suportado da pasta.

    Antes de gravar um arquivo, apaga os trechos antigos do mesmo documento. Um arquivo que
    falha ao ser lido ou cortado, ou que não tem texto, entra em ``skipped`` e não para os
    demais.

    Args:
        folder: Pasta com os documentos (lida recursivamente).
        store: Armazém de destino; ``init`` é chamado aqui.
        embedder: Gerador de embeddings; o ``model_key`` dele é gravado junto dos vetores.
        reset: Se verdadeiro, apaga o índice inteiro antes de começar.
        max_chars: Tamanho máximo de cada trecho. None (ou 0) usa RAG_CHUNK_CHARS.
        overlap: Sobreposição entre partes. None usa RAG_OVERLAP_CHARS.

    Returns:
        O resumo com arquivos indexados, trechos gravados e arquivos pulados.

    Raises:
        FileNotFoundError: Se ``folder`` não for uma pasta.
        ValueError: Se o armazém recusar os vetores (modelo diferente do índice, tamanhos
            misturados ou, no Postgres, dimensão diferente de 1536).
        RuntimeError: Se o provedor de embeddings devolver menos ou mais vetores que o pedido.
    """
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
        # Um arquivo ruim não pode parar os outros.
        except Exception as exc:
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
    """Executa a CLI: lê os argumentos, monta o LLM, o cache e o armazém, ingere e imprime o resumo.

    Sem DATABASE_URL e sem ``--reset``, acrescenta ao índice em memória já salvo em
    RAG_INDEX_DIR (se houver manifest.json) e salva o índice de volta ao fim.

    Args:
        argv: Argumentos da linha de comando sem o nome do programa; None usa ``sys.argv``.

    Returns:
        Código de saída: 0 se pelo menos um arquivo foi indexado, 1 se nenhum.
    """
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
        store = MemoryStore.load(cfg.index_dir)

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
    """Ponto de entrada de ``python -m app.rag.ingest``: configura o log, roda ``_main`` e sai com o código dele."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    # O psycopg assíncrono precisa do laço de eventos "selector" no Windows.
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(asyncio.run(_main()))


if __name__ == "__main__":
    main()
