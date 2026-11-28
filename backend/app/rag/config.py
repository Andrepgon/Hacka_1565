"""Ajustes do RAG, lidos de variáveis de ambiente opcionais (nenhuma é obrigatória).

Ordem de busca de cada nome: o ambiente do processo, depois backend/.env, depois o
.env um nível acima de backend/ (os mesmos arquivos que Settings lê, com a mesma prioridade).
Valor vazio conta como ausente e cai no próximo lugar ou no padrão.

| Variável             | Padrão                        | Significado                                      |
|----------------------|-------------------------------|--------------------------------------------------|
| RAG_INDEX_DIR        | backend/rag_index             | pasta onde o MemoryStore salva e lê o índice     |
| RAG_CACHE_PATH       | backend/data/rag_cache.sqlite | cache de embeddings (sha256 de modelo + texto)   |
| RAG_CHUNK_CHARS      | 1600                          | máximo de caracteres por trecho (~400 tokens)    |
| RAG_OVERLAP_CHARS    | 200                           | sobreposição levada para a parte seguinte        |
| RAG_MIN_SIMILARITY   | 0.2                           | cosseno abaixo disso não entra na lista de vetores |
| RAG_POOL             | 30                            | candidatos por canal antes da fusão              |

Calibre RAG_MIN_SIMILARITY com perguntas reais: o valor depende do modelo de embedding.
"""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parents[2]
# O arquivo mais à direita vence, como em Settings. Os testes trocam por () para que um
# .env local não mude o resultado (tests/conftest.py).
ENV_FILES: tuple[Path, ...] = (BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env")


@lru_cache
def _dotenv(paths: tuple[Path, ...]) -> dict[str, str]:
    """Devolve os valores dos arquivos .env, lidos uma vez por processo e por tupla de caminhos.

    Args:
        paths: Arquivos .env em ordem crescente de prioridade; os que não existem são ignorados.

    Returns:
        Dicionário nome -> valor, com o arquivo posterior sobrescrevendo o anterior. Nomes
        sem valor no arquivo ficam de fora. Vazio se nenhum arquivo existir.
    """
    merged: dict[str, str] = {}
    for path in paths:
        if path.is_file():
            merged.update({k: v for k, v in dotenv_values(path).items() if v is not None})
    return merged


def _env(name: str, default: str, files: dict[str, str] | None = None) -> str:
    """Devolve o valor da variável: ambiente do processo, depois os .env, depois o padrão.

    Args:
        name: Nome da variável (ex.: "RAG_POOL").
        default: Valor usado quando a variável está ausente ou vazia nos dois lugares.
        files: Valores lidos dos .env por ``_dotenv``; None equivale a nenhum arquivo.

    Returns:
        O valor sem espaços nas pontas, como texto.
    """
    value = os.environ.get(name, "").strip() or (files or {}).get(name, "").strip()
    return value or default


@dataclass(frozen=True)
class RagConfig:
    """Ajustes do RAG já convertidos para o tipo certo (ver a tabela do módulo).

    Attributes:
        index_dir: Pasta do índice do MemoryStore (RAG_INDEX_DIR).
        cache_path: Arquivo SQLite do cache de embeddings (RAG_CACHE_PATH).
        chunk_chars: Máximo de caracteres por trecho (RAG_CHUNK_CHARS).
        overlap_chars: Caracteres do fim de uma parte repetidos no início da seguinte
            (RAG_OVERLAP_CHARS).
        min_similarity: Cosseno mínimo para um trecho entrar no canal de vetores
            (RAG_MIN_SIMILARITY).
        pool: Candidatos que cada canal traz antes da fusão (RAG_POOL).
    """

    index_dir: Path
    cache_path: Path
    chunk_chars: int
    overlap_chars: int
    min_similarity: float
    pool: int


def rag_config() -> RagConfig:
    """Lê os ajustes RAG_* a cada chamada e devolve um RagConfig.

    O ambiente do processo é relido sempre; os .env são lidos uma vez por processo.

    Returns:
        Os ajustes com os padrões da tabela do módulo onde a variável não foi definida.

    Raises:
        ValueError: Se RAG_CHUNK_CHARS, RAG_OVERLAP_CHARS ou RAG_POOL não forem inteiros,
            ou RAG_MIN_SIMILARITY não for número.
    """
    files = _dotenv(ENV_FILES)
    return RagConfig(
        index_dir=Path(_env("RAG_INDEX_DIR", str(BACKEND_DIR / "rag_index"), files)),
        cache_path=Path(_env("RAG_CACHE_PATH", str(BACKEND_DIR / "data" / "rag_cache.sqlite"), files)),
        chunk_chars=int(_env("RAG_CHUNK_CHARS", "1600", files)),
        overlap_chars=int(_env("RAG_OVERLAP_CHARS", "200", files)),
        min_similarity=float(_env("RAG_MIN_SIMILARITY", "0.2", files)),
        pool=int(_env("RAG_POOL", "30", files)),
    )
