"""Rotas HTTP do chat do template: POST /api/chat (turno em SSE) e GET /api/chats/{chat_id}.

O `main.py` monta estas rotas em produção. Quem as chama é o front React do template
(`front/`), que não é usado na demo (README.md); nenhuma tela do Olho na Pista chama este chat.
O chat do site da Vercel é outra função (`V1_Site/site/api/chat.js`), não esta rota.
"""

import uuid
from typing import Literal, get_args

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from app.agent.actions import BUTTON_ACTIONS
from app.agent.turn import run_turn
from app.events import Emitter
from app.services import Services
from app.sse import sse_response

router = APIRouter()

# Só as ações de botão podem ser forçadas por um cliente (veja actions.BUTTON_ACTIONS).
# As outras (clarify, propose, ...) precisam de argumentos do roteador e recebem 422.
ButtonAction = Literal["confirm", "cancel"]
assert set(get_args(ButtonAction)) == BUTTON_ACTIONS, "keep ButtonAction in sync with BUTTON_ACTIONS"


class ChatRequest(BaseModel):
    """Corpo de POST /api/chat: uma mensagem, uma ação de botão ou as duas.

    Attributes:
        chat_id: Chat a continuar (até 100 caracteres); sem ele, o turno cria um chat novo.
        message: Texto do usuário, até 8000 caracteres.
        client_message_id: Id que o cliente dá à mensagem (até 100 caracteres). Reenviar o mesmo
            id repete a resposta já salva.
        action: `confirm` ou `cancel`, vindo de um botão; pula o roteador do LLM.
    """

    chat_id: str | None = Field(default=None, max_length=100)
    message: str = Field(default="", max_length=8_000)
    client_message_id: str | None = Field(default=None, max_length=100)
    action: ButtonAction | None = None

    @model_validator(mode="after")
    def message_or_action(self) -> "ChatRequest":
        """Devolve o próprio pedido se ele tem texto ou ação.

        Raises:
            ValueError: Mensagem vazia (ou só espaços) e sem ação; o FastAPI responde 422.
        """
        if not self.message.strip() and self.action is None:
            raise ValueError("send a message or an action")
        return self


def _services(request: Request) -> Services:
    """Devolve os serviços do app guardados em `app.state` no boot."""
    return request.app.state.services


@router.post("/chat")
async def chat(body: ChatRequest, request: Request):
    """Roda um turno do chat do template e devolve a resposta como fluxo SSE (`text/event-stream`).

    Os eventos seguem docs/CONTRATO.md: `turn.start`, passos, texto, fontes, `cost` e, sempre por
    último, `done`. A mensagem chega a `run_turn` sem espaços nas pontas.
    """
    emitter = Emitter(turn_id=uuid.uuid4().hex[:12])
    source = run_turn(
        _services(request), emitter, chat_id=body.chat_id, message=body.message.strip(),
        client_message_id=body.client_message_id, action=body.action,
    )
    return sse_response(source, emitter)


@router.get("/chats/{chat_id}")
async def get_chat(chat_id: str, request: Request):
    """Devolve o histórico de um chat: `{"chat_id", "messages": [{"role", "content", "sources"?}]}`.

    As mensagens vêm em ordem de gravação; `sources` só aparece quando a mensagem tem fontes.
    Responde 404 se o chat não existe.
    """
    store = _services(request).store
    if await store.get_chat(chat_id) is None:
        raise HTTPException(status_code=404, detail="chat not found")
    messages = []
    for m in await store.list_messages(chat_id):
        item = {"role": m["role"], "content": m["content"]}
        if m["sources"]:
            item["sources"] = m["sources"]
        messages.append(item)
    return {"chat_id": chat_id, "messages": messages}
