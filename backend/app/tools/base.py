"""Contrato de ferramenta do chat do template (docs/CONTRATO.md).

Uma ferramenta devolve dois canais:
- `for_model`: texto que o LLM lê (regras e dados). O laço agêntico acrescenta as citações como
  evidências numeradas [n].
- `display`: o que a tela mostra (vira um evento `tool.display`): `cards`, `points` de mapa,
  `table`...
"""

from dataclasses import dataclass, field
from typing import Literal

import httpx
from pydantic import BaseModel

from app.cost import CostLedger
from app.settings import Settings


class Citation(BaseModel):
    """Uma fonte que a ferramenta trouxe e que a resposta pode citar como [n].

    Attributes:
        title: Nome da fonte mostrado ao modelo e na tela.
        snippet: Trecho da fonte; o laço corta para o modelo e para a tela.
        url: Endereço da fonte, se houver.
        kind: Origem: `doc` (documentos do RAG), `web` (busca web) ou `tool` (outra ferramenta).
    """

    title: str
    snippet: str
    url: str | None = None
    kind: Literal["doc", "web", "tool"] = "doc"


class ToolResult(BaseModel):
    """O que uma ferramenta devolve ao laço agêntico.

    Attributes:
        for_model: Texto que o modelo lê.
        display: O que a tela mostra (`cards`, `points`, ...), ou None para nada.
        citations: Fontes que a resposta pode citar.
        status: `ok`, `empty` (não achou nada) ou `error`.
    """

    for_model: str
    display: dict | None = None
    citations: list[Citation] = []
    status: Literal["ok", "empty", "error"] = "ok"

    @classmethod
    def error(cls, message: str) -> "ToolResult":
        """Devolve um resultado de erro com `for_model` = "ERRO: <message>" e status `error`."""
        return cls(for_model=f"ERRO: {message}", status="error")


@dataclass
class ToolContext:
    """O que uma ferramenta pode usar; o laço agêntico monta um por turno.

    Attributes:
        chat_id: Chat do turno.
        settings: Configurações do app.
        http: Cliente HTTP compartilhado.
        ledger: Controle de custo do turno, ou None.
        extras: Dicionário livre para dependências extras. O laço não preenche e nenhuma
            ferramenta atual lê.
    """

    chat_id: str
    settings: Settings
    http: httpx.AsyncClient
    ledger: CostLedger | None = None
    extras: dict = field(default_factory=dict)
