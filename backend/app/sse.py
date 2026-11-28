"""Relay: async generator of events -> SSE StreamingResponse.

- One pending `__anext__` task at a time; `asyncio.wait` with a timeout lets us
  send a keepalive without cancelling the source.
- Silence for `ping_every` seconds -> `: ping` comment (proxies keep the line open).
- The source raises -> log with a short ref, send `error`, then `done`.
- `done` is ALWAYS the last event (added here if the source did not send it).
- Client disconnects -> the pending step is cancelled and the source closed
  (stops spending tokens).
"""

import asyncio
import logging
import secrets
from typing import AsyncIterator

from fastapi.responses import StreamingResponse

from app.events import Emitter, encode

log = logging.getLogger(__name__)

PING = ": ping\n\n"  # SSE comment, ignored by parsers
SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",  # ask nginx-like proxies not to buffer
}
GENERIC_ERROR = "Algo deu errado neste turno. Tente de novo."


async def _shutdown(step: asyncio.Task | None, source: AsyncIterator[dict]) -> None:
    if step is not None and not step.done():
        step.cancel()
        await asyncio.gather(step, return_exceptions=True)
    closer = getattr(source, "aclose", None)
    if closer is not None:
        try:
            await closer()
        except Exception:  # a broken source must not mask the original outcome
            log.debug("source aclose failed", exc_info=True)


async def relay(
    source: AsyncIterator[dict], emitter: Emitter, ping_every: float = 15.0
) -> AsyncIterator[str]:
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
        yield encode(emitter.make("done"))  # the source ended or failed without it
    finally:
        await _shutdown(step, source)


def sse_response(source: AsyncIterator[dict], emitter: Emitter, status_code: int = 200) -> StreamingResponse:
    return StreamingResponse(
        relay(source, emitter),
        status_code=status_code,
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
