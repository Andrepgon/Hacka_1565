"""Tipos de um turno do chat do template: o estado que passa pelo grafo e as dependências do turno."""

from dataclasses import dataclass
from typing import TypedDict

import httpx

from app.cost import CostLedger
from app.settings import Settings
from app.store import ChatStore


class TurnState(TypedDict, total=False):
    """Estado de um turno, que os nós do grafo leem e atualizam.

    `turn.py` preenche todas as chaves no começo de cada turno, porque o checkpointer guarda os
    valores do turno anterior.

    Attributes:
        chat_id: Id do chat.
        message: Mensagem atual do usuário (pode ser vazia quando vem só um botão).
        forced_action: Ação escolhida por um botão (`confirm` ou `cancel`), ou None.
        history: Mensagens anteriores `{"role", "content"}`, já cortadas, sem a mensagem atual.
        summary: Resumo incremental das mensagens que saíram do histórico.
        pending: Proposta esperando `confirm` ou `cancel`, ou None.
        decision: A `router.Decision` do turno, como dicionário.
        answer: Texto que é salvo como mensagem do assistente.
        sources: Eventos `source` da resposta.
        refused: Se a trava de escopo recusou o turno.
    """

    chat_id: str
    message: str
    forced_action: str | None
    history: list[dict]
    summary: str
    pending: dict | None
    decision: dict
    answer: str
    sources: list[dict]
    refused: bool


@dataclass
class TurnDeps:
    """Dependências do turno, passadas aos nós como contexto de execução do LangGraph (fora do checkpoint).

    Attributes:
        settings: Configurações do app.
        store: Armazém dos chats.
        ledger: Controle de custo do turno; recusa chamadas que passariam do orçamento.
        http: Cliente HTTP compartilhado do app.
    """

    settings: Settings
    store: ChatStore
    ledger: CostLedger
    http: httpx.AsyncClient
