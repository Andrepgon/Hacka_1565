"""Repasse: um gerador assíncrono de eventos vira uma resposta SSE (Server-Sent Events) em streaming.

Só `api/chat.py` (o chat do template) usa `sse_response`; nenhuma tela do produto consome.

- Uma tarefa `__anext__` pendente por vez; `asyncio.wait` com tempo limite permite mandar o
  keepalive sem cancelar a fonte.
- `ping_every` segundos de silêncio (15 s por padrão, como manda `docs/CONTRATO.md`) geram o
  comentário `: ping`, para os proxies manterem a conexão aberta.
- A fonte levanta exceção: registra no log com uma ref curta, manda `error` e depois `done`.
- `done` é SEMPRE o último evento (acrescentado aqui se a fonte não mandou).
- O cliente desconecta: a tarefa pendente é cancelada e a fonte é fechada (para de gastar
  tokens).
"""

import asyncio
import logging
import secrets
from typing import AsyncIterator

from fastapi.responses import StreamingResponse

from app.events import Emitter, encode

log = logging.getLogger(__name__)

PING = ": ping\n\n"  # comentário SSE, ignorado pelos leitores
SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",  # pede aos proxies do tipo nginx que não segurem a resposta
}
GENERIC_ERROR = "Algo deu errado neste turno. Tente de novo."


async def _shutdown(step: asyncio.Task | None, source: AsyncIterator[dict]) -> None:
    """Cancela a tarefa pendente (se houver) e fecha a fonte; erro ao fechar só vai para o log.

    Args:
        step: Tarefa `__anext__` ainda em andamento, ou None.
        source: Gerador de eventos; é fechado com `aclose` quando tem esse método.
    """
    if step is not None and not step.done():
        step.cancel()
        await asyncio.gather(step, return_exceptions=True)
    closer = getattr(source, "aclose", None)
    if closer is not None:
        try:
            await closer()
        except Exception:  # uma fonte quebrada não pode esconder o resultado original
            log.debug("source aclose failed", exc_info=True)


async def relay(
    source: AsyncIterator[dict], emitter: Emitter, ping_every: float = 15.0
) -> AsyncIterator[str]:
    """Lê os eventos da fonte e os entrega como quadros SSE, sempre terminando em `done`.

    Os eventos da fonte saem como vieram (já com envelope). Quando a fonte manda `done`, o
    repasse termina ali. Uma exceção da fonte vira o evento `error` com `reason="internal"`, a
    mensagem genérica e uma ref de 12 caracteres hexadecimais, a mesma do log.

    Args:
        source: Gerador assíncrono de eventos já com envelope (feitos pelo `emitter`).
        emitter: Emissor do turno, usado para criar `error` e `done` com a numeração certa.
        ping_every: Segundos de silêncio antes de cada `: ping`.

    Yields:
        Textos prontos para a resposta: quadros `data: ...` e comentários `: ping`.
    """
    step: asyncio.Task | None = None
    try:
        while True:
            if step is None:
                step = asyncio.ensure_future(source.__anext__())
            ready, _ = await asyncio.wait({step}, timeout=ping_every)
            if not ready:
                yield PING
                continue
            current, step = step, None
            try:
                event = current.result()
            except StopAsyncIteration:
                break
            except Exception:
                ref = secrets.token_hex(6)
                log.exception("turn stream failed ref=%s", ref)
                yield encode(emitter.make("error", reason="internal", message=GENERIC_ERROR, ref=ref))
                break
            yield encode(event)
            if event.get("type") == "done":
                return
        yield encode(emitter.make("done"))  # a fonte terminou ou falhou sem mandar `done`
    finally:
        await _shutdown(step, source)


def sse_response(source: AsyncIterator[dict], emitter: Emitter, status_code: int = 200) -> StreamingResponse:
    """Devolve a StreamingResponse `text/event-stream` que repassa a fonte com `relay` (sem cache, sem buffer de proxy)."""
    return StreamingResponse(
        relay(source, emitter),
        status_code=status_code,
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
