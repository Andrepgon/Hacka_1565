"""Um turno do chat do template como gerador assíncrono de eventos SSE (Server-Sent Events).

Ordem: `turn.start`, (passos, texto, fontes, ...), `cost`. O relay SSE (`app/sse.py`) acrescenta
o `done` no fim e transforma exceções inesperadas em `error` seguido de `done`.

Também cuida da trava por chat, da idempotência por `client_message_id`, do corte do histórico,
do resumo incremental e da tradução dos erros do LLM em mensagens fixas para o usuário.
"""

import logging
from typing import AsyncIterator

from app.agent.prompts import PROMPT_VERSION
from app.agent.router import Decision
from app.agent.state import TurnDeps
from app.cost import BudgetExceeded, CostLedger
from app.events import Emitter
from app.llm import ModelUnavailableError, ModelConfigError, call_model
from app.memory import summary_messages, trim_history
from app.services import Services
from app.store import new_id

log = logging.getLogger(__name__)

BUDGET_MESSAGE = "Esta pergunta passou do limite de custo por resposta. Tente algo mais simples ou mais específico."
LLM_DOWN_MESSAGE = "O modelo não respondeu agora. Tente de novo em instantes."
LLM_CONFIG_MESSAGE = "O modelo de IA não está configurado neste servidor. Confira o /health e o log do backend."
BUSY_MESSAGE = "Ainda estou respondendo a mensagem anterior deste chat."
# Os textos para o usuário são fixos: o erro do provedor (str(exc)) só vai para o log, com a ref.


async def run_turn(
    services: Services, emitter: Emitter, *, chat_id: str | None, message: str,
    client_message_id: str | None = None, action: str | None = None,
) -> AsyncIterator[dict]:
    """Roda um turno do chat e gera os eventos SSE já com envelope (`seq`, `turn_id`).

    O primeiro evento é sempre `turn.start` com o `chat_id`. Se outro turno do mesmo chat ainda
    estiver rodando, gera um `error` com motivo `chat_busy` e termina. A trava por chat
    (`Services.locks`) só vale dentro do processo; o Railway roda uma réplica só (`railway.json`).

    Args:
        services: Serviços do app (configurações, ChatStore, grafo, travas, cliente HTTP).
        emitter: Carimba `seq` e `turn_id` nos eventos deste turno.
        chat_id: Chat a continuar; None cria um id novo.
        message: Texto do usuário, já sem espaços nas pontas.
        client_message_id: Id que o cliente dá à mensagem. Repetir o mesmo id devolve a resposta
            já salva, sem nova chamada ao LLM.
        action: Ação forçada por botão (`confirm` ou `cancel`), ou None.

    Yields:
        Eventos SSE do turno, na ordem descrita no módulo.
    """
    chat_id = chat_id or new_id()
    # Só ids e versão no log: nunca o conteúdo da mensagem.
    log.info("turn start chat=%s turn=%s prompt=%s", chat_id, emitter.turn_id, PROMPT_VERSION)
    yield emitter.make("turn.start", chat_id=chat_id)

    lock = services.locks[chat_id]
    if lock.locked():
        yield emitter.make("error", reason="chat_busy", ref="busy", message=BUSY_MESSAGE)
        return
    async with lock:
        async for event in _run_locked(services, emitter, chat_id, message, client_message_id, action):
            yield event


async def _run_locked(services, emitter, chat_id, message, client_message_id, action):
    """Corpo do turno, rodado com a trava do chat; gera os eventos depois de `turn.start`.

    Passos:
        1. Garante que o chat existe.
        2. Se já existe resposta salva para `client_message_id`, repete as fontes, o texto num único
           `text.delta` e um `cost` zerado, e termina.
        3. Corta o histórico em HISTORY_MAX_TOKENS e salva a mensagem do usuário (uma vez só por
           `client_message_id`; sem texto, salva "(<ação>)").
        4. Atualiza o resumo incremental e roda o grafo, repassando os eventos dos nós.
        5. Salva a resposta do assistente, se houver, com `meta` (ação, PROMPT_VERSION, custo em
           micro-dólares), emite `suggestions` se o roteador sugeriu e o turno não foi recusado,
           e termina com `cost`.

    Orçamento estourado vira `refusal` (motivo `budget`) e a mensagem `BUDGET_MESSAGE` é salva
    como resposta. Modelo fora ou sem configuração vira `error` (`llm_unavailable` ou
    `llm_not_configured`); nesses casos a resposta só é salva se o grafo já tinha produzido
    `answer`. Outras exceções sobem para o relay SSE.

    Args:
        services: Serviços do app.
        emitter: Carimbador de eventos do turno.
        chat_id: Id do chat.
        message: Texto do usuário.
        client_message_id: Id da mensagem dado pelo cliente, ou None.
        action: Ação forçada por botão, ou None.

    Yields:
        Eventos SSE com envelope.
    """
    store, settings = services.store, services.settings
    await store.ensure_chat(chat_id)

    # Idempotência: o mesmo client_message_id repete a resposta salva, sem nova chamada ao LLM.
    if client_message_id:
        previous = await store.find_reply(chat_id, client_message_id)
        if previous is not None:
            for source in previous["sources"]:
                yield emitter.make("source", **source)
            yield emitter.make("text.delta", text=previous["content"])
            yield emitter.make("cost", usd_micros=0, tokens_in=0, tokens_out=0)
            return

    ledger = CostLedger(settings.turn_budget_micros)
    chat = await store.get_chat(chat_id) or {}
    stored = await store.list_messages(chat_id)
    history_all = [{"role": m["role"], "content": m["content"]} for m in stored]
    kept, dropped = trim_history(history_all + [{"role": "user", "content": message}],
                                 settings.history_max_tokens)
    # A mensagem atual vai à parte, fora do histórico.
    history = kept[:-1]

    if not (client_message_id and await store.has_client_message(chat_id, client_message_id)):
        await store.add_message(chat_id, "user", message or f"({action})", client_message_id=client_message_id)

    deps = TurnDeps(settings=settings, store=store, ledger=ledger, http=services.http)
    final: dict = {}
    try:
        summary = await _update_summary(store, chat_id, chat, dropped, ledger)
        # Todas as chaves são preenchidas: o checkpointer guarda os valores do turno anterior.
        state_in = {
            "chat_id": chat_id, "message": message, "forced_action": action, "history": history,
            "summary": summary, "pending": chat.get("pending"), "decision": {}, "answer": "",
            "sources": [], "refused": False,
        }
        config = {"configurable": {"thread_id": chat_id}}
        async for mode, chunk in services.graph.astream(state_in, config, context=deps,
                                                        stream_mode=["custom", "values"]):
            if mode == "custom":
                yield emitter.wrap(chunk)
            else:
                final = chunk
    except BudgetExceeded as exc:
        log.info("turn refused by budget: %s", exc)
        yield emitter.make("refusal", reason="budget", message=BUDGET_MESSAGE)
        final = {"answer": BUDGET_MESSAGE}
    # O llm.py já registrou no log o tipo do erro, a ref e a pilha de chamadas.
    except ModelUnavailableError as exc:
        yield emitter.make("error", reason="llm_unavailable", message=LLM_DOWN_MESSAGE, ref=exc.ref)
    except ModelConfigError as exc:
        # Texto do próprio app (chave ausente, cascata mal escrita), sem segredos.
        log.error("llm not configured: %s", exc)
        yield emitter.make("error", reason="llm_not_configured", message=LLM_CONFIG_MESSAGE, ref="config")

    answer = final.get("answer") or ""
    decision = final.get("decision") or {}
    if answer:
        await store.add_message(
            chat_id, "assistant", answer, sources=final.get("sources") or [], reply_to=client_message_id,
            meta={"action": decision.get("action"), "prompt_version": PROMPT_VERSION,
                  "usd_micros": ledger.spent_micros},
        )
    if decision.get("suggestions") and not final.get("refused"):
        yield emitter.make("suggestions", items=Decision.model_validate(decision).suggestions)
    yield emitter.make("cost", **ledger.summary())


async def _update_summary(store, chat_id: str, chat: dict, dropped: list[dict], ledger: CostLedger) -> str:
    """Incorpora ao resumo do chat as mensagens que saíram do histórico e devolve o resumo atual.

    Só as mensagens ainda não resumidas (depois de `summarized_count`) vão ao modelo do papel
    `router`. Se não há mensagens novas, devolve o resumo salvo sem chamar o modelo. Resposta vazia
    do modelo mantém o resumo anterior. Grava o resumo e o novo `summarized_count` no chat.

    Args:
        store: Armazém dos chats.
        chat_id: Id do chat.
        chat: O chat como `get_chat` devolve (pode ser vazio).
        dropped: Mensagens cortadas do histórico neste turno, das mais antigas para as mais novas.
        ledger: Controle de custo do turno.

    Raises:
        BudgetExceeded: A chamada passaria do orçamento do turno.
        ModelUnavailableError: Todos os modelos do papel `router` falharam.
        ModelConfigError: O papel `router` não está configurado.
    """
    summary = chat.get("summary") or ""
    done = chat.get("summarized_count") or 0
    new = dropped[done:]
    if not new:
        return summary
    result = await call_model("router", summary_messages(summary, new), ledger=ledger)
    summary = result.text.strip() or summary
    await store.update_chat(chat_id, summary=summary, summarized_count=len(dropped))
    return summary
