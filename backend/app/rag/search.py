"""Busca híbrida: vetores + BM25 (+ códigos exatos), fundidos por Reciprocal Rank Fusion (RRF).

    hits = await hybrid_search("qual o horário da coleta seletiva?", k=5)

Contrato usado por tools/builtin.py (search_docs), o único chamador no app. Cada
resultado é um dicionário com:
    title, snippet, text, url, score, chunk_id, doc_id, source, section, page, channels

Por que três listas:
- vetores acham paráfrases, mas perdem códigos e números exatos;
- BM25 (ou o full-text do Postgres) acha palavras exatas, mas perde sinônimos;
- a lista de códigos resgata trechos que contêm um código digitado pelo usuário
  ('ABC-123', '12.3', '2024/001') mesmo quando os outros dois canais os põem lá embaixo.

O RRF usa só as posições (pontuação = soma de 1/(60 + posição)), então as escalas
diferentes de pontuação dos canais nunca precisam de calibração. Se os embeddings
falharem (sem chave, provedor fora) ou o índice tiver sido feito com outro modelo, a
busca segue só com os canais léxico e de códigos em vez de falhar.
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

# Códigos: 'ABC-123', '12.3', '2024/001', 'A12B' e números longos (protocolos, CEPs).
_CODE_SEP = re.compile(r"\b[\w]+(?:[-./][\w]+)+\b")
_ALNUM = re.compile(r"\b(?=\w*\d)(?=\w*[^\W\d_])\w{3,}\b")
_LONG_NUMBER = re.compile(r"\b\d{5,}\b")


def extract_codes(query: str) -> list[str]:
    """Extrai da consulta os trechos com cara de código, para o canal de códigos exatos.

    Entram: palavras ligadas por "-", "." ou "/" que tenham algum dígito ('ABC-123',
    '12.3', '2024/001'); palavras de 3 ou mais caracteres que misturam letra e dígito
    ('A12B'); e números de 5 ou mais dígitos.

    Args:
        query: Texto digitado pelo usuário.

    Returns:
        Os códigos sem repetição, na ordem acima (separados, alfanuméricos, números longos).
        Lista vazia se não houver nenhum.
    """
    found: list[str] = []
    for m in _CODE_SEP.finditer(query):
        if any(ch.isdigit() for ch in m.group()):
            found.append(m.group())
    found += _ALNUM.findall(query)
    found += _LONG_NUMBER.findall(query)
    return list(dict.fromkeys(found))


def rrf(rankings: list[list[str]], k: int = RRF_K) -> dict[str, float]:
    """Funde várias listas ordenadas por Reciprocal Rank Fusion.

    Args:
        rankings: Listas de ids, cada uma do melhor para o pior. Um id repetido na mesma
            lista conta só na primeira posição.
        k: Constante que suaviza o peso das primeiras posições. Padrão ``RRF_K`` (60).

    Returns:
        Dicionário id -> soma, em todas as listas, de 1/(k + posição), com posição a partir
        de 1. Vazio se todas as listas forem vazias.
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for pos, item in enumerate(dict.fromkeys(ranking), 1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + pos)
    return scores


def to_hit(chunk: Chunk, score: float, channels: list[str], snippet_chars: int = 300) -> dict:
    """Converte um trecho no dicionário de resultado do contrato do módulo.

    Args:
        chunk: Trecho encontrado.
        score: Pontuação RRF; sai arredondada em 6 casas.
        channels: Canais que acharam o trecho ("vector", "lexical", "code").
        snippet_chars: Tamanho máximo do resumo. Padrão 300.

    Returns:
        Dicionário com title (``display_title``), snippet (o texto inteiro se couber; senão
        cortado na última palavra inteira antes do limite, com "…"), text, url, score,
        chunk_id, doc_id, source, section (``section_label``), page e channels.
    """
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
# Armazém e gerador de embeddings padrão (substituíveis por set_*; só os testes chamam set_*)
# ---------------------------------------------------------------------------

_store_override: VectorStore | None = None
_embedder_override: Embedder | None = None
_pg_stores: dict[str, PgVectorStore] = {}
_pg_ready: set[str] = set()
# Pasta do índice -> (data de modificação do manifest.json, armazém carregado).
_memory: dict[str, tuple[float, MemoryStore]] = {}
_default_embedder: Embedder | None = None
_lock = asyncio.Lock()


def set_store(store: VectorStore | None) -> None:
    """Faz toda busca sem ``store`` explícito usar este armazém; None volta ao padrão."""
    global _store_override
    _store_override = store


def set_embedder(embedder: Embedder | None) -> None:
    """Faz toda busca sem ``embedder`` explícito usar este gerador; None volta ao padrão."""
    global _embedder_override
    _embedder_override = embedder


def _database_url() -> str:
    """Devolve a DATABASE_URL das configurações com que o LLM do app foi montado.

    Se o LLM ainda não foi configurado, lê das configurações globais (``get_settings``).

    Returns:
        A URL do Postgres, ou texto vazio quando não há banco configurado.
    """
    try:
        from app.llm import get_llm

        return get_llm().settings.database_url
    except RuntimeError:
        from app.settings import get_settings

        return get_settings().database_url


def _memory_store(index_dir: Path) -> MemoryStore:
    """Devolve o índice em memória salvo na pasta, recarregando quando a ingestão o reescreve.

    A troca é percebida pela data de modificação do manifest.json. Sem manifest, devolve um
    armazém vazio (sempre o mesmo para a pasta). Um índice que não carrega (arquivos
    inconsistentes ou ilegíveis) é registrado no log como erro e trocado por um armazém vazio.

    Args:
        index_dir: Pasta do índice (RAG_INDEX_DIR).

    Returns:
        O MemoryStore da pasta, possivelmente vazio.
    """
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
    """Devolve o armazém usado pelas buscas.

    Ordem: o de ``set_store``, se houver; com DATABASE_URL, um PgVectorStore por URL; senão
    o índice em memória de RAG_INDEX_DIR. Com DATABASE_URL, a primeira chamada por URL roda
    o schema.sql (CREATE EXTENSION vector e a tabela rag_chunks) naquele banco, sob trava.
    Depois de dar certo, não roda de novo no mesmo processo; se falhar, a próxima chamada
    tenta outra vez.

    Returns:
        O armazém pronto para busca.

    Raises:
        Exception: Erros do psycopg ao conectar ou aplicar o schema.sql chegam a quem chama.
    """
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
    """Devolve o gerador de embeddings das buscas: o de ``set_embedder`` ou um padrão único com cache em RAG_CACHE_PATH."""
    global _default_embedder
    if _embedder_override is not None:
        return _embedder_override
    if _default_embedder is None:
        _default_embedder = Embedder(cache=EmbeddingCache(rag_config().cache_path))
    return _default_embedder


# ---------------------------------------------------------------------------
# Busca
# ---------------------------------------------------------------------------


async def _vector_ranking(store: VectorStore, embedder: Embedder, query: str, pool: int,
                          min_similarity: float) -> tuple[list[tuple[Chunk, float]], bool]:
    """Roda o canal de vetores, ou o pula quando não dá para gerar o vetor da consulta.

    O canal é pulado (com aviso no log) quando o índice foi feito com outro modelo de
    embedding ou quando ler o modelo do índice ou gerar o vetor da consulta falha por
    qualquer motivo. A consulta ao armazém (``vector_search``) fica fora dessa proteção.

    Args:
        store: Armazém a consultar.
        embedder: Gerador do vetor da consulta.
        query: Texto da consulta.
        pool: Máximo de candidatos pedidos ao armazém.
        min_similarity: Cosseno mínimo; candidatos abaixo disso saem da lista.

    Returns:
        Tupla (lista de (trecho, cosseno) do mais parecido ao menos, canal usado). O segundo
        item é False, com lista vazia, quando o canal foi pulado.
    """
    try:
        index_model = await store.model_key()
        if index_model is not None and index_model != embedder.model_key:
            log.warning("RAG index built with %r, embedder is %r: lexical only (re-ingest to fix)",
                        index_model, embedder.model_key)
            return [], False
        qvec = await embedder.embed_one(query)
    # Sem chave, provedor fora...: segue sem o canal de vetores.
    except Exception as exc:
        log.warning("RAG vector channel skipped: %s: %s", type(exc).__name__, exc)
        return [], False
    hits = await store.vector_search(qvec, pool, embedder.model_key)
    return [(c, s) for c, s in hits if s >= min_similarity], True


async def hybrid_search(query: str, k: int = 5, *, store: VectorStore | None = None,
                        embedder: Embedder | None = None, pool: int | None = None,
                        min_similarity: float | None = None, rescue_codes: bool = True) -> list[dict]:
    """Devolve os k melhores trechos para a consulta, fundindo os canais de vetores, léxico e códigos.

    Cada canal traz até ``pool`` candidatos; a ordem final é a pontuação RRF (empate
    desfeito pelo chunk_id). Sem vetor da consulta, a busca segue só com os canais léxico
    e de códigos (ver ``_vector_ranking``).

    Args:
        query: Pergunta ou termos de busca; espaços nas pontas são ignorados.
        k: Máximo de resultados.
        store: Armazém a usar; None usa ``get_store``.
        embedder: Gerador de embeddings; None usa ``get_embedder``.
        pool: Candidatos por canal; None usa o maior entre RAG_POOL e ``k``.
        min_similarity: Cosseno mínimo do canal de vetores; None usa RAG_MIN_SIMILARITY.
        rescue_codes: Se falso, não roda o canal de códigos exatos.

    Returns:
        Até k dicionários no formato de ``to_hit``, do melhor para o pior. Lista vazia se a
        consulta for vazia, se k <= 0, se o índice estiver vazio ou se nada casar.

    Raises:
        Exception: Erros de ``get_store`` e do armazém em ``count``, ``vector_search``,
            ``lexical_search`` e ``code_search`` (ex.: Postgres fora do ar) chegam a quem chama; só a leitura do
            modelo do índice e o embedding da consulta são protegidos.
    """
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
