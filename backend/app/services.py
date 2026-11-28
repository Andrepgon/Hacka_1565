"""Serviços compartilhados pelo app inteiro, montados uma vez por create_app() e guardados em app.state.services."""

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.llm import LLM
from app.settings import Settings
from app.store import ChatStore


@dataclass
class Services:
    """Dependências de longa duração do app, iguais para todas as requisições e salas.

    O produto usa `settings` e `http` (o pré-dado passa `http` ao geocodificador oficial). `store`,
    `graph`, `locks` e `store_fallback` servem à pilha do chat do template (app/agent, app/api/chat.py).

    Attributes:
        settings: Configurações do processo.
        llm: Cliente de LLM (modelo de linguagem) montado por `make_llm`.
        store: Armazenamento dos chats do template.
        http: Cliente HTTP assíncrono compartilhado, com tempo máximo de 15 s por requisição; fechado no
            desligamento.
        graph: Grafo LangGraph compilado do chat do template.
        store_fallback: Texto preenchido quando o store configurado falhou no boot e o app passou a usar
            memória; vazio quando não houve queda.
        locks: Uma trava por chat, criada na primeira consulta ao id.
    """

    settings: Settings
    llm: LLM
    store: ChatStore
    http: httpx.AsyncClient
    graph: Any  # LangGraph compilado
    # Preenchido quando o store configurado falhou no boot e o app caiu para a memória.
    store_fallback: str = ""
    # Uma trava por chat: uma segunda mensagem enquanto um turno roda recebe "chat_busy".
    # Só dentro do processo (uma réplica). Cresce com o número de chats; aceitável no hackathon.
    locks: dict[str, asyncio.Lock] = field(default_factory=lambda: defaultdict(asyncio.Lock))
