"""Embeddings em lotes, com cache pelo hash do conteúdo.

Embedding é o vetor numérico que representa o sentido de um texto; textos parecidos
ficam com vetores próximos. Todas as chamadas passam por ``app.llm.embed_texts``
(modelo MODEL_EMBEDDINGS; com LLM_FAKE=1, vetores falsos determinísticos). Os testes
injetam a própria ``embed_fn``.

A chave do cache é sha256(model_key + texto): mudou o modelo ou o texto (inclusive as
linhas de contexto do trecho), o vetor é recalculado. Vetores falsos e reais nunca se
misturam porque a chave do modelo falso começa com "fake:".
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
    """Devolve o vetor em float32 com norma L2 igual a 1, para o produto escalar virar cosseno.

    Args:
        vec: Sequência de números (lista ou array).

    Returns:
        O vetor normalizado; o vetor nulo volta como está.
    """
    v = np.asarray(vec, dtype=np.float32)
    norm = float(np.linalg.norm(v))
    return v / norm if norm > 0 else v


def cache_key(model_key: str, text: str) -> str:
    """Devolve a chave do cache: sha256 em hexadecimal de ``model_key``, quebra de linha e ``text``."""
    return hashlib.sha256(f"{model_key}\n{text}".encode("utf-8")).hexdigest()


class EmbeddingCache:
    """Tabela SQLite mínima de chave -> bytes float32 do vetor. Com path=None fica só em memória."""

    def __init__(self, path: Path | str | None = None):
        """Abre (ou cria) o banco e a tabela ``emb``.

        Args:
            path: Arquivo SQLite; a pasta é criada se faltar. None usa um banco em memória,
                perdido ao fim do processo.
        """
        target = ":memory:"
        if path is not None:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            target = str(path)
        self._db = sqlite3.connect(target, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS emb (key TEXT PRIMARY KEY, dims INT, vec BLOB)")
        self._db.commit()

    def get_many(self, keys: list[str]) -> dict[str, np.ndarray]:
        """Busca os vetores já guardados para as chaves.

        Args:
            keys: Chaves de ``cache_key``.

        Returns:
            Dicionário chave -> vetor float32 só com as chaves encontradas; vazio se nenhuma.
        """
        found: dict[str, np.ndarray] = {}
        # Consulta em blocos de 500 chaves por causa do limite de variáveis por comando do SQLite.
        for i in range(0, len(keys), 500):
            batch = keys[i:i + 500]
            marks = ",".join("?" * len(batch))
            for key, _dims, blob in self._db.execute(
                    f"SELECT key, dims, vec FROM emb WHERE key IN ({marks})", batch):
                found[key] = np.frombuffer(blob, dtype=np.float32).copy()
        return found

    def put_many(self, items: dict[str, np.ndarray]) -> None:
        """Grava os vetores (substitui os de mesma chave) e confirma a transação.

        Args:
            items: Chave de ``cache_key`` -> vetor.
        """
        self._db.executemany("INSERT OR REPLACE INTO emb (key, dims, vec) VALUES (?, ?, ?)",
                             [(k, int(v.shape[0]), v.astype(np.float32).tobytes()) for k, v in items.items()])
        self._db.commit()

    def close(self) -> None:
        """Fecha a conexão SQLite. Nenhum código do app chama este método."""
        self._db.close()


def default_model_key() -> str:
    """Devolve a chave do modelo de embedding do LLM configurado no app.

    É o primeiro modelo da cascata "embeddings" (ex.: "text-embedding-3-small"), ou
    "fake:<modelo>" quando o app roda com o provedor falso (LLM_FAKE=1).

    Raises:
        RuntimeError: Se o LLM ainda não foi configurado com ``app.llm.set_llm``.
        ModelConfigError: Se a cascata "embeddings" estiver vazia ou mal escrita.
    """
    from app.llm import FakeProvider, get_llm, parse_cascade

    llm = get_llm()
    model = parse_cascade(llm.settings.cascade_for("embeddings"), "embeddings")[0]
    return f"fake:{model}" if isinstance(llm.provider, FakeProvider) else model


async def _default_embed_fn(texts: list[str]) -> list[list[float]]:
    """Gera os embeddings pelo ponto único do app, ``app.llm.embed_texts``, na ordem dos textos."""
    from app.llm import embed_texts

    return await embed_texts(texts)


class Embedder:
    """Transforma textos em vetores float32 normalizados (norma L2 = 1), com cache e em lotes.

    Attributes:
        cache: Cache de vetores; None desliga o cache.
        batch_size: Máximo de textos por chamada ao provedor.
        calls: Quantas chamadas ao provedor já foram feitas (os testes e a CLI de ingestão leem).
    """

    def __init__(self, embed_fn: EmbedFn | None = None, *, model_key: str | None = None,
                 cache: EmbeddingCache | None = None, batch_size: int = 64):
        """Prepara o gerador de embeddings.

        Args:
            embed_fn: Função assíncrona que recebe textos e devolve um vetor por texto, na
                mesma ordem. None usa ``app.llm.embed_texts``.
            model_key: Nome do modelo usado na chave do cache e gravado no índice. None
                descobre na primeira leitura de ``model_key`` (ver ``default_model_key``).
            cache: Cache de vetores; None recalcula tudo a cada chamada.
            batch_size: Máximo de textos por chamada ao provedor. Padrão 64.
        """
        self._embed_fn = embed_fn or _default_embed_fn
        self._model_key = model_key
        self.cache = cache
        self.batch_size = batch_size
        self.calls = 0

    @property
    def model_key(self) -> str:
        """Nome do modelo de embedding; sem valor no construtor, vem de ``default_model_key`` e fica guardado.

        Raises:
            RuntimeError: Se precisar de ``default_model_key`` e o LLM do app não estiver configurado.
            ModelConfigError: Se precisar de ``default_model_key`` e a cascata "embeddings"
                estiver vazia ou mal escrita.
        """
        if self._model_key is None:
            self._model_key = default_model_key()
        return self._model_key

    async def embed(self, texts: list[str]) -> list[np.ndarray]:
        """Devolve um vetor normalizado por texto, na ordem de ``texts``.

        Busca primeiro no cache; só os textos que faltam (sem repetição) vão ao provedor,
        em lotes de ``batch_size``. Os vetores novos são gravados no cache.

        Args:
            texts: Textos a transformar; repetidos são calculados uma vez.

        Returns:
            Lista de vetores float32 do mesmo tamanho de ``texts``; vazia se ``texts`` for vazia.

        Raises:
            RuntimeError: Se o provedor devolver um número de vetores diferente do pedido no lote.
        """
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
        """Devolve o vetor normalizado de um texto só (atalho de ``embed``)."""
        return (await self.embed([text]))[0]
