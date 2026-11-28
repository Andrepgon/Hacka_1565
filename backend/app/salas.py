"""One private demo per visitor ("sala"), so one visitor's clicks never show up for another.

A browser is recognised by the `olho_sala` cookie. Each sala has its own simulated world, its own
occurrences, tickets, decisions and route plan, all in memory (a redeploy clears them).

Requests without the cookie that do not come from a browser (curl, scripts, the tests) keep using
the single shared state in `app.state` (the one backed by Postgres), so the README's curl examples
work as before. `SALAS_POR_VISITANTE=0` turns the whole thing off: everyone shares `app.state` again.
"""

import re
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import Request

COOKIE = "olho_sala"
TTL_S = 6 * 3600  # a sala nobody touched for this long is dropped
MAX_SALAS = 60  # ceiling of salas in memory; the oldest one leaves first
_ID = re.compile(r"^[a-f0-9]{32}$")


@dataclass
class Sala:
    pre_dado: Any  # app.api.pre_dado.PreDado
    pos_dado: Any  # app.pos_dado.store.MemoryPosDadoStore
    rotas: Any  # app.rotas.agente.EstadoRotas
    usada_em: float = 0.0  # clock, for the time limit
    ordem: int = 0  # use counter, to tell the oldest apart even inside one clock tick


class Salas:
    def __init__(self, fabrica: Callable[[], Sala], max_salas: int = MAX_SALAS, ttl_s: float = TTL_S):
        self._fabrica, self._max, self._ttl = fabrica, max_salas, ttl_s
        self._salas: dict[str, Sala] = {}
        self._usos = 0

    def __len__(self) -> int:
        return len(self._salas)

    def obter(self, sala_id: str) -> Sala:
        agora = time.monotonic()
        sala = self._salas.get(sala_id)
        if sala is None:
            self._abrir_espaco(agora)
            sala = self._salas[sala_id] = self._fabrica()
        self._usos += 1
        sala.usada_em, sala.ordem = agora, self._usos
        return sala

    def _abrir_espaco(self, agora: float) -> None:
        for sid in [s for s, sala in self._salas.items() if agora - sala.usada_em > self._ttl]:
            del self._salas[sid]
        while len(self._salas) >= self._max:
            del self._salas[min(self._salas, key=lambda s: self._salas[s].ordem)]


def identificar(request: Request) -> tuple[str | None, bool]:
    """(sala id, whether the cookie still has to be set). (None, False) = shared state."""
    cookie = request.cookies.get(COOKIE, "")
    if _ID.match(cookie):
        return cookie, False
    if "Mozilla" in request.headers.get("user-agent", ""):  # every browser says so; curl and scripts do not
        return uuid.uuid4().hex, True
    return None, False


def _sala(request: Request) -> Sala | None:
    salas: Salas | None = getattr(request.app.state, "salas", None)
    sala_id = getattr(request.state, "sala_id", None)
    return salas.obter(sala_id) if salas is not None and sala_id else None


def pre_dado_de(request: Request):
    sala = _sala(request)
    return sala.pre_dado if sala else request.app.state.pre_dado


def pos_dado_de(request: Request):
    sala = _sala(request)
    return sala.pos_dado if sala else request.app.state.pos_dado


def rotas_de(request: Request):
    sala = _sala(request)
    return sala.rotas if sala else request.app.state.rotas
