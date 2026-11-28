"""Uma demonstração privada por visitante ("sala"), para o clique de um visitante não aparecer para outro.

O navegador é reconhecido pelo cookie `olho_sala`. Cada sala tem o próprio mundo simulado, as próprias
ocorrências, chamados, decisões e plano de rotas, tudo em memória (um redeploy apaga).

Requisições sem o cookie que não vêm de navegador (curl, scripts, os testes) usam o estado compartilhado
único de `app.state` (o que usa o Postgres quando há DATABASE_URL), para os exemplos de curl do README
funcionarem. `SALAS_POR_VISITANTE=0` desliga tudo: todos voltam a dividir `app.state`.
"""

import re
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import Request

COOKIE = "olho_sala"
TTL_S = 6 * 3600  # sala que ninguém usou por esse tempo (em segundos) é descartada
MAX_SALAS = 60  # teto de salas em memória; a usada há mais tempo sai primeiro
_ID = re.compile(r"^[a-f0-9]{32}$")  # formato de uuid4().hex, o id que identificar() cria


@dataclass
class Sala:
    """Estado de uma demonstração privada.

    Attributes:
        pre_dado: Estado do pré-dado da sala (`app.api.pre_dado.PreDado`), com armazenamento em memória.
        pos_dado: Armazenamento do pós-dado da sala (`app.pos_dado.store.MemoryPosDadoStore`).
        rotas: Último plano de rotas da sala (`app.rotas.agente.EstadoRotas`).
        usada_em: Relógio monotônico do último uso, em segundos, para o limite de tempo.
        ordem: Contador de usos, para achar a sala usada há mais tempo mesmo dentro do mesmo tique do relógio.
    """

    pre_dado: Any  # app.api.pre_dado.PreDado
    pos_dado: Any  # app.pos_dado.store.MemoryPosDadoStore
    rotas: Any  # app.rotas.agente.EstadoRotas
    usada_em: float = 0.0
    ordem: int = 0


class Salas:
    """Guarda as salas em memória pelo id do cookie, criando sob demanda e descartando as velhas."""

    def __init__(self, fabrica: Callable[[], Sala], max_salas: int = MAX_SALAS, ttl_s: float = TTL_S):
        """Prepara o conjunto vazio de salas.

        Args:
            fabrica: Função que cria uma sala nova (em create_app, `nova_sala`).
            max_salas: Máximo de salas guardadas ao mesmo tempo.
            ttl_s: Segundos sem uso depois dos quais uma sala é descartada.
        """
        self._fabrica, self._max, self._ttl = fabrica, max_salas, ttl_s
        self._salas: dict[str, Sala] = {}
        self._usos = 0

    def __len__(self) -> int:
        """Devolve quantas salas estão em memória agora."""
        return len(self._salas)

    def obter(self, sala_id: str) -> Sala:
        """Devolve a sala do id, criando uma nova se ela não existir, e marca o uso.

        Antes de criar, descarta as salas sem uso há mais de `ttl_s` e, se ainda estiver no teto, as
        usadas há mais tempo. Uma sala só é descartada quando outra precisa ser criada.

        Args:
            sala_id: Id da sala, o valor do cookie `olho_sala`.

        Returns:
            A sala do visitante, com `usada_em` e `ordem` atualizados.
        """
        agora = time.monotonic()
        sala = self._salas.get(sala_id)
        if sala is None:
            self._abrir_espaco(agora)
            sala = self._salas[sala_id] = self._fabrica()
        self._usos += 1
        sala.usada_em, sala.ordem = agora, self._usos
        return sala

    def _abrir_espaco(self, agora: float) -> None:
        """Remove as salas vencidas e, se preciso, as usadas há mais tempo, até caber mais uma.

        Args:
            agora: Relógio monotônico atual, em segundos.
        """
        for sid in [s for s, sala in self._salas.items() if agora - sala.usada_em > self._ttl]:
            del self._salas[sid]
        while len(self._salas) >= self._max:
            del self._salas[min(self._salas, key=lambda s: self._salas[s].ordem)]


def identificar(request: Request) -> tuple[str | None, bool]:
    """Decide a qual sala a requisição pertence.

    Cookie `olho_sala` válido (32 caracteres hexadecimais) devolve esse id. Sem cookie válido, um
    user-agent com "Mozilla" ganha um id novo; qualquer outro cliente fica no estado compartilhado.

    Args:
        request: Requisição recebida.

    Returns:
        A tupla (id da sala, se o cookie ainda tem de ser gravado na resposta). `(None, False)` quer dizer
        estado compartilhado.
    """
    cookie = request.cookies.get(COOKIE, "")
    if _ID.match(cookie):
        return cookie, False
    if "Mozilla" in request.headers.get("user-agent", ""):  # todo navegador manda "Mozilla"; curl e scripts não
        return uuid.uuid4().hex, True
    return None, False


def _sala(request: Request) -> Sala | None:
    """Devolve a sala marcada pelo middleware, ou None para o estado compartilhado ou salas desligadas."""
    salas: Salas | None = getattr(request.app.state, "salas", None)
    sala_id = getattr(request.state, "sala_id", None)
    return salas.obter(sala_id) if salas is not None and sala_id else None


def pre_dado_de(request: Request):
    """Devolve o estado do pré-dado (`PreDado`) da sala do visitante, ou o compartilhado de `app.state`."""
    sala = _sala(request)
    return sala.pre_dado if sala else request.app.state.pre_dado


def pos_dado_de(request: Request):
    """Devolve o armazenamento do pós-dado da sala do visitante, ou o compartilhado de `app.state`."""
    sala = _sala(request)
    return sala.pos_dado if sala else request.app.state.pos_dado


def rotas_de(request: Request):
    """Devolve o estado do agente de rotas (`EstadoRotas`) da sala do visitante, ou o compartilhado."""
    sala = _sala(request)
    return sala.rotas if sala else request.app.state.rotas
