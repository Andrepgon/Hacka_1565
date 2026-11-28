"""Armazéns de vetores para os trechos do RAG.

- MemoryStore: cosseno com numpy + BM25 em Python puro. Salvo numa pasta
  (manifest.json + chunks.jsonl + vectors.npy). Serve até ~100 mil trechos.
- PgVectorStore: Postgres + pgvector (DATABASE_URL), com índice HNSW (busca aproximada
  de vizinhos) para os vetores e o full-text do Postgres (tsvector) para o canal léxico.

Cada armazém lembra qual modelo de embedding o construiu (``model_key``). Vetores de
outro modelo nunca são comparados: a busca segue sem o canal de vetores.

Não confundir com ``app.store.MemoryStore``, que guarda os chats do template.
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
# Tem de ser igual ao vector(1536) do schema.sql: 1536 é a dimensão do text-embedding-3-small,
# o MODEL_EMBEDDINGS padrão. Trocar de modelo exige mudar os dois e reindexar.
PG_DIMS = 1536

Hit = tuple[Chunk, float]


class VectorStore(Protocol):
    """Interface comum do MemoryStore e do PgVectorStore, usada pela busca e pela ingestão."""

    async def init(self) -> None:
        """Prepara o armazém para uso (no Postgres, aplica o schema.sql)."""
        ...

    async def close(self) -> None:
        """Libera recursos do armazém."""
        ...

    async def count(self) -> int:
        """Devolve quantos trechos estão guardados."""
        ...

    async def model_key(self) -> str | None:
        """Devolve o modelo de embedding que construiu o índice, ou None se não houver modelo registrado.

        No MemoryStore, o modelo continua registrado depois de ``delete_doc`` e só some com
        ``clear``; no PgVectorStore, é None quando a tabela está vazia.
        """
        ...

    async def upsert(self, chunks: list[Chunk], vectors: list[np.ndarray], model_key: str) -> None:
        """Grava os trechos com os vetores (um por trecho, na mesma ordem), substituindo os de mesmo chunk_id."""
        ...

    async def delete_doc(self, doc_id: str) -> None:
        """Apaga todos os trechos de um documento."""
        ...

    async def clear(self) -> None:
        """Apaga o índice inteiro."""
        ...

    async def vector_search(self, qvec: np.ndarray, n: int, model_key: str) -> list[Hit]:
        """Devolve até n (trecho, cosseno) do mais parecido ao menos, só entre vetores de ``model_key``."""
        ...

    async def lexical_search(self, query: str, n: int) -> list[Hit]:
        """Devolve até n (trecho, pontuação por palavras), da maior pontuação para a menor."""
        ...

    async def code_search(self, codes: list[str], n: int) -> list[Hit]:
        """Devolve até n (trecho, quantos códigos contém), só trechos que contêm um código inteiro."""
        ...


def lexical_text(c: Chunk) -> str:
    """Devolve o texto usado nos canais léxico e de códigos: título, caminho de seções e texto, um por linha."""
    return f"{c.title}\n{c.section_label}\n{c.text}"


# ---------------------------------------------------------------------------
# MemoryStore
# ---------------------------------------------------------------------------


class MemoryStore:
    """Índice de trechos em memória: cosseno com numpy e BM25, salvo e lido de uma pasta.

    A matriz de vetores e o BM25 são montados na primeira busca depois de cada escrita.
    """

    def __init__(self) -> None:
        """Cria um índice vazio, sem modelo de embedding definido."""
        self._chunks: dict[str, Chunk] = {}
        self._vectors: dict[str, np.ndarray] = {}
        self._model_key: str | None = None
        self._ids: list[str] = []
        self._matrix: np.ndarray | None = None
        self._bm25: BM25 | None = None

    # -- ciclo de vida --
    async def init(self) -> None:
        """Não faz nada: o índice em memória não precisa de preparo."""
        return None

    async def close(self) -> None:
        """Não faz nada: não há conexão a fechar."""
        return None

    async def count(self) -> int:
        """Devolve quantos trechos estão no índice."""
        return len(self._chunks)

    async def model_key(self) -> str | None:
        """Devolve o modelo de embedding gravado no índice, ou None se nada foi gravado desde a criação ou o ``clear``."""
        return self._model_key

    def _dirty(self) -> None:
        """Descarta a matriz e o BM25 montados, para a próxima busca remontá-los."""
        self._matrix = None
        self._bm25 = None

    def _build(self) -> None:
        """Monta a matriz de vetores e o BM25 a partir dos trechos atuais, se ainda não estiverem montados."""
        if self._matrix is not None:
            return
        self._ids = list(self._chunks)
        if self._ids:
            self._matrix = np.vstack([self._vectors[i] for i in self._ids]).astype(np.float32)
        else:
            self._matrix = np.zeros((0, 0), dtype=np.float32)
        self._bm25 = BM25([lexical_text(self._chunks[i]) for i in self._ids])

    # -- escritas --
    async def upsert(self, chunks: list[Chunk], vectors: list[np.ndarray], model_key: str) -> None:
        """Grava os trechos e vetores, substituindo os de mesmo chunk_id, e registra o modelo.

        Args:
            chunks: Trechos a gravar.
            vectors: Um vetor por trecho, na mesma ordem.
            model_key: Modelo de embedding que gerou os vetores.

        Raises:
            ValueError: Se as listas tiverem tamanhos diferentes, se o índice já tiver trechos
                de outro modelo (é preciso reingerir com --reset) ou se os vetores ficarem com
                tamanhos diferentes dentro do índice.
        """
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
        """Apaga os trechos do documento; o modelo gravado no índice continua o mesmo."""
        for cid in [cid for cid, c in self._chunks.items() if c.doc_id == doc_id]:
            del self._chunks[cid]
            del self._vectors[cid]
        self._dirty()

    async def clear(self) -> None:
        """Apaga todos os trechos e esquece o modelo de embedding."""
        self._chunks.clear()
        self._vectors.clear()
        self._model_key = None
        self._dirty()

    # -- leituras --
    async def vector_search(self, qvec: np.ndarray, n: int, model_key: str) -> list[Hit]:
        """Devolve os n trechos de maior produto escalar com o vetor da consulta.

        Com vetores normalizados, o produto escalar é o cosseno.

        Args:
            qvec: Vetor da consulta, já normalizado.
            n: Máximo de resultados.
            model_key: Modelo que gerou ``qvec``.

        Returns:
            Tuplas (trecho, cosseno) do maior para o menor. Lista vazia se o índice estiver
            vazio, se ``model_key`` não for o do índice ou se as dimensões não baterem (este
            último caso vai ao log como aviso).
        """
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
        """Devolve até n (trecho, pontuação BM25) sobre ``lexical_text``, da maior para a menor; só pontuação acima de zero."""
        if not self._chunks:
            return []
        self._build()
        return [(self._chunks[self._ids[i]], s) for i, s in self._bm25.top(query, n)]

    async def code_search(self, codes: list[str], n: int) -> list[Hit]:
        """Devolve os trechos que contêm algum código literalmente, sem diferenciar maiúsculas nem acentos.

        O código precisa aparecer inteiro: "art 15" não casa com "art 150".

        Args:
            codes: Códigos extraídos da consulta; textos vazios são ignorados.
            n: Máximo de resultados.

        Returns:
            Até n tuplas (trecho, quantos dos códigos ele contém), da maior contagem para a
            menor. Lista vazia se não houver código ou nenhum trecho casar.
        """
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

    # -- persistência --
    def save(self, folder: Path | str) -> None:
        """Salva o índice na pasta: vectors.npy, chunks.jsonl e, por último, manifest.json.

        O manifest.json é escrito num arquivo temporário e renomeado no fim; a presença e a
        data de modificação dele indicam índice completo, e é por ela que a busca percebe
        que precisa recarregar.

        Args:
            folder: Pasta de destino; é criada se faltar.
        """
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
        # O manifest vai por último: a presença e a data de modificação dele significam "índice completo".
        tmp = folder / "manifest.json.tmp"
        tmp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        os.replace(tmp, folder / "manifest.json")

    @classmethod
    def load(cls, folder: Path | str) -> "MemoryStore":
        """Lê um índice salvo por ``save``.

        Args:
            folder: Pasta com manifest.json, vectors.npy e chunks.jsonl.

        Returns:
            Um MemoryStore com os trechos, os vetores e o modelo do manifest.

        Raises:
            ValueError: Se o número de trechos ou o formato da matriz não baterem com o manifest.
            OSError: Se algum dos arquivos não puder ser lido.
            KeyError: Se faltar "n_chunks" ou "dims" no manifest.
        """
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
    """Diz se o código aparece inteiro no texto, sem letra, dígito ou "_" colado antes ou depois.

    Os dois textos já devem vir normalizados por ``fold``. Ex.: "art 15" não casa com "art 150".
    """
    pattern = r"(?<![\w])" + re.escape(folded_code) + r"(?![\w])"
    return re.search(pattern, folded_text) is not None


# ---------------------------------------------------------------------------
# PgVectorStore
# ---------------------------------------------------------------------------


def _vec_literal(vec: np.ndarray) -> str:
    """Escreve o vetor no formato de texto do pgvector, "[x1,x2,...]", com 7 algarismos significativos."""
    return "[" + ",".join(f"{float(x):.7g}" for x in vec) + "]"


_COLUMNS = "chunk_id, doc_id, source, title, section, page, part, parts, url, text, metadata"


def _row_to_chunk(row) -> Chunk:
    """Monta um Chunk a partir das 11 primeiras colunas de uma linha de rag_chunks (ordem de ``_COLUMNS``).

    A coluna section, gravada como "A > B", volta a ser lista; metadata aceita dicionário
    ou texto JSON.
    """
    cid, doc_id, source, title, section, page, part, parts, url, text, metadata = row[:11]
    return Chunk(chunk_id=cid, doc_id=doc_id, source=source, title=title, text=text,
                 section=[s for s in section.split(" > ") if s] if section else [],
                 page=page, part=part, parts=parts, url=url,
                 metadata=metadata if isinstance(metadata, dict) else json.loads(metadata or "{}"))


def or_tsquery(query: str) -> str | None:
    """Monta a expressão "a | b | c" (qualquer um dos termos) para o to_tsquery do Postgres.

    Só passam palavras (letras, dígitos e "_"), em minúsculas, sem stopwords e sem
    repetição, o que impede operadores do to_tsquery vindos do usuário. Os acentos ficam:
    a configuração 'portuguese' reduz ao radical, mas não tira acento.

    Args:
        query: Texto da consulta.

    Returns:
        A expressão, ou None se não sobrar nenhum termo.
    """
    terms = list(dict.fromkeys(t for t in WORD.findall(query.lower()) if not is_stopword(t)))
    return " | ".join(terms) if terms else None


class PgVectorStore:
    """Armazém de trechos na tabela rag_chunks do Postgres, com pgvector e full-text.

    Abre uma conexão curta por operação, sem prepared statements, porque o pooler de
    transação do Supabase não os aceita. Para mais tráfego, troque por
    psycopg_pool.AsyncConnectionPool.

    Attributes:
        url: DATABASE_URL do Postgres.
        ts_config: Configuração de idioma do full-text; tem de ser a mesma do schema.sql.
    """

    def __init__(self, url: str, *, ts_config: str = "portuguese"):
        """Guarda a URL e a configuração do full-text; não conecta ainda.

        Args:
            url: DATABASE_URL do Postgres.
            ts_config: Configuração de idioma do to_tsquery. Padrão "portuguese", a do schema.sql.
        """
        self.url = url
        self.ts_config = ts_config

    async def _connect(self):
        """Abre uma conexão assíncrona com autocommit e prepared statements desligados."""
        import psycopg

        return await psycopg.AsyncConnection.connect(self.url, autocommit=True, prepare_threshold=None)

    async def _fetch(self, sql: str, params: tuple = ()) -> list[tuple]:
        """Roda uma consulta numa conexão própria e devolve todas as linhas (lista vazia se não houver)."""
        async with await self._connect() as conn:
            cur = await conn.execute(sql, params)
            return await cur.fetchall()

    async def init(self) -> None:
        """Aplica o schema.sql (idempotente): extensão vector, tabela rag_chunks e índices."""
        sql = SCHEMA_PATH.read_text(encoding="utf-8")
        async with await self._connect() as conn:
            # Sem parâmetros, o psycopg aceita vários comandos SQL de uma vez.
            await conn.execute(sql)

    async def close(self) -> None:
        """Não faz nada: cada operação já fecha a própria conexão."""
        return None

    async def count(self) -> int:
        """Devolve quantas linhas há em rag_chunks."""
        return int((await self._fetch("SELECT count(*) FROM rag_chunks"))[0][0])

    async def model_key(self) -> str | None:
        """Devolve o embedding_model de uma linha qualquer de rag_chunks, ou None se a tabela estiver vazia."""
        rows = await self._fetch("SELECT embedding_model FROM rag_chunks LIMIT 1")
        return rows[0][0] if rows else None

    async def upsert(self, chunks: list[Chunk], vectors: list[np.ndarray], model_key: str) -> None:
        """Insere os trechos em rag_chunks, atualizando todas as colunas quando o chunk_id já existe.

        Diferente do MemoryStore, não confere se o índice já tem trechos de outro modelo:
        cada linha guarda o próprio embedding_model, e a busca por vetores filtra por ele.

        Args:
            chunks: Trechos a gravar.
            vectors: Um vetor por trecho, na mesma ordem, com ``PG_DIMS`` dimensões.
            model_key: Modelo de embedding, gravado em embedding_model.

        Raises:
            ValueError: Se as listas tiverem tamanhos diferentes ou algum vetor não tiver
                ``PG_DIMS`` (1536) dimensões; os vetores falsos de LLM_FAKE=1 não cabem.
        """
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
        """Apaga de rag_chunks as linhas do documento."""
        async with await self._connect() as conn:
            await conn.execute("DELETE FROM rag_chunks WHERE doc_id = %s", (doc_id,))

    async def clear(self) -> None:
        """Apaga todas as linhas de rag_chunks (a tabela continua existindo)."""
        async with await self._connect() as conn:
            await conn.execute("DELETE FROM rag_chunks")

    async def vector_search(self, qvec: np.ndarray, n: int, model_key: str) -> list[Hit]:
        """Devolve os n trechos mais próximos do vetor da consulta pela distância de cosseno do pgvector.

        Args:
            qvec: Vetor da consulta.
            n: Máximo de resultados.
            model_key: Só entram linhas com este embedding_model.

        Returns:
            Tuplas (trecho, 1 - distância de cosseno) do mais parecido ao menos; vazia se
            nenhuma linha for do modelo.
        """
        vec = _vec_literal(qvec)
        rows = await self._fetch(
            f"SELECT {_COLUMNS}, 1 - (embedding <=> %s::vector) AS sim FROM rag_chunks "
            "WHERE embedding_model = %s ORDER BY embedding <=> %s::vector LIMIT %s",
            (vec, model_key, vec, n))
        return [(_row_to_chunk(r), float(r[11])) for r in rows]

    async def lexical_search(self, query: str, n: int) -> list[Hit]:
        """Busca por palavras no full-text do Postgres (coluna tsv), com qualquer termo da consulta.

        Returns:
            Até n tuplas (trecho, ts_rank_cd) da maior pontuação para a menor; vazia se a
            consulta não tiver termos ou nada casar.
        """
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
        """Devolve os trechos que contêm algum código inteiro, como no MemoryStore.

        Para cada código, pré-seleciona até n linhas com ILIKE (sem diferenciar maiúsculas)
        no texto ou no título (não na seção) e confirma em Python com ``_contains_code`` sobre
        o texto normalizado. Como o ILIKE diferencia acentos e não olha a seção, a pré-seleção
        pode deixar de fora trechos que o MemoryStore acharia.

        Args:
            codes: Códigos extraídos da consulta; textos vazios são ignorados.
            n: Máximo de resultados (e de linhas pré-selecionadas por código).

        Returns:
            Até n tuplas (trecho, quantos dos códigos ele contém), da maior contagem para a
            menor. Lista vazia se não houver código ou nenhum trecho casar.
        """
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
