"""Tipos de evento SSE (Server-Sent Events) do chat do template e a codificação de cada quadro.

Espelho de `front/src/api/events.ts`, o front React do template. Quem usa este módulo é a pilha
do chat do template (`agent/`, `api/chat.py` e `sse.py`); as telas do produto não consomem estes
eventos. O contrato dos eventos está em `docs/CONTRATO.md`.

Todo evento tem o envelope {"type", "seq", "turn_id", ...campos}. Os campos são validados pelo
modelo pydantic do tipo (campo a mais é recusado), então um erro de digitação vira falha de
teste em vez de um defeito silencioso na tela.

O código que produz eventos escreve dicionários crus: `ev("step", id="route", ...)`.
`Emitter.make()` os valida e acrescenta o envelope.
"""

import json
from typing import Literal

from pydantic import BaseModel


class EventFields(BaseModel, extra="forbid"):
    """Base dos campos de todo evento: campo desconhecido é erro de validação."""


class TurnStart(EventFields):
    """Evento `turn.start`: o primeiro de cada turno, com o id do chat."""

    chat_id: str


class Step(EventFields):
    """Evento `step`: uma etapa do turno mudou de estado.

    Attributes:
        id: Id da etapa (`scope`, `route`, `tool:<call_id>`, `answer`, `commit`).
        label: Texto da etapa para a tela.
        status: Estado da etapa.
    """

    id: str
    label: str
    status: Literal["running", "done", "skipped", "error"]


class TextDelta(EventFields):
    """Evento `text.delta`: um pedaço da resposta em texto."""

    text: str


class Source(EventFields):
    """Evento `source`: uma fonte citada no texto como `[n]`.

    Attributes:
        n: Número da citação no texto.
        title: Título da fonte.
        snippet: Trecho da fonte.
        url: Endereço da fonte, quando existe.
        kind: Origem: documento carregado, busca web ou ferramenta.
    """

    n: int
    title: str
    snippet: str
    url: str | None = None
    kind: Literal["doc", "web", "tool"] = "doc"


class ToolDisplay(EventFields):
    """Evento `tool.display`: saída visual de uma ferramenta.

    Attributes:
        tool: Nome da ferramenta.
        display: Objeto livre para a tela (o front desenha `title`, `cards`, `table` e `points`).
    """

    tool: str
    display: dict


class Question(EventFields):
    """Evento `question`: o agente precisa de uma resposta do usuário.

    Attributes:
        id: Id da pergunta.
        text: Texto da pergunta.
        options: Opções de resposta, quando há (o contrato limita a 4).
    """

    id: str
    text: str
    options: list[str] | None = None


class Proposal(EventFields):
    """Evento `proposal`: ação que só acontece depois de o usuário confirmar.

    Attributes:
        id: Id da proposta.
        summary: Resumo da ação proposta.
        expires_at: Quando a proposta vence, em texto ISO 8601 (data e hora em UTC).
    """

    id: str
    summary: str
    expires_at: str


class Suggestions(EventFields):
    """Evento `suggestions`: próximos passos sugeridos pelo roteador (o contrato limita a 3)."""

    items: list[str]


class Cost(EventFields):
    """Evento `cost`: custo do turno no fim (micro-USD e tokens de entrada e de saída)."""

    usd_micros: int
    tokens_in: int
    tokens_out: int


class Refusal(EventFields):
    """Evento `refusal`: o turno foi recusado (fora do escopo ou orçamento estourado).

    Attributes:
        reason: Motivo curto (`out_of_scope`, `scope_unverified` ou `budget`).
        message: Texto em português para o usuário, escrito no código (não vem do modelo); o
            de `out_of_scope` inclui o escopo configurado.
    """

    reason: str
    message: str


class Error(EventFields):
    """Evento `error`: o turno falhou; sempre seguido de `done`.

    Attributes:
        reason: Motivo curto (`chat_busy`, `llm_unavailable`, `llm_not_configured`, `internal`).
        message: Texto fixo em português para o usuário (nunca o texto do provedor).
        ref: Referência para achar o erro no log (12 caracteres hexadecimais), ou um texto fixo
            quando não há o que procurar no log (`busy` em `chat_busy`, `config` em
            `llm_not_configured`).
    """

    reason: str
    message: str
    ref: str


class Done(EventFields):
    """Evento `done`: o último de todo turno, sem campos."""

    pass


EVENT_MODELS: dict[str, type[EventFields]] = {
    "turn.start": TurnStart,
    "step": Step,
    "text.delta": TextDelta,
    "source": Source,
    "tool.display": ToolDisplay,
    "question": Question,
    "proposal": Proposal,
    "suggestions": Suggestions,
    "cost": Cost,
    "refusal": Refusal,
    "error": Error,
    "done": Done,
}


def ev(type_: str, **fields) -> dict:
    """Devolve um evento cru `{"type", ...campos}`, ainda sem validação e sem envelope."""
    return {"type": type_, **fields}


class Emitter:
    """Valida os eventos de um turno e carimba neles `seq` e `turn_id`.

    Attributes:
        turn_id: Id do turno, repetido em todo evento.
        seq: Número do último evento emitido (começa em 0; o primeiro evento leva 1).
    """

    def __init__(self, turn_id: str):
        """Começa a contagem do turno em 0."""
        self.turn_id = turn_id
        self.seq = 0

    def make(self, type_: str, **fields) -> dict:
        """Valida os campos pelo modelo do tipo e devolve o evento com o envelope.

        Campos com valor None ficam de fora do evento. Cada chamada que dá certo soma 1 em `seq`.

        Args:
            type_: Tipo do evento, uma chave de EVENT_MODELS (`step`, `text.delta`...).
            **fields: Campos do evento.

        Returns:
            `{"type", "seq", "turn_id", ...campos}`.

        Raises:
            ValueError: O tipo não existe.
            pydantic.ValidationError: Os campos não batem com o modelo do tipo.
        """
        model = EVENT_MODELS.get(type_)
        if model is None:
            raise ValueError(f"unknown event type: {type_!r}")
        body = model(**fields).model_dump(exclude_none=True)
        self.seq += 1
        return {"type": type_, "seq": self.seq, "turn_id": self.turn_id, **body}

    def wrap(self, raw: dict) -> dict:
        """Faz o mesmo que `make` com um evento cru de `ev()`.

        Raises:
            KeyError: O evento cru não tem `type`.
            ValueError: O tipo não existe.
            pydantic.ValidationError: Os campos não batem com o modelo do tipo.
        """
        fields = {k: v for k, v in raw.items() if k != "type"}
        return self.make(raw["type"], **fields)


def encode(event: dict) -> str:
    """Devolve um quadro SSE: `data: <json numa linha só>` seguido de linha em branco (acentos sem escape)."""
    return f"data: {json.dumps(event, ensure_ascii=False, separators=(',', ':'))}\n\n"
