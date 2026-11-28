"""Rotas HTTP do agente de rotas (contrato: docs/contrato-rotas.md). Tudo aqui é SIMULADO.

    POST /api/rotas/propor              o agente monta as rotas de hoje a partir dos chamados abertos e reabertos
    GET  /api/rotas                     o último plano (ou {"plano": null})
    POST /api/rotas/{orgao}/aprovar     o gestor aprova a rota da equipe daquele órgão
    POST /api/rotas/{orgao}/refazer     o gestor pede outra rota para a equipe daquele órgão

Cada visitante com o cookie da sala tem o seu próprio plano (app.salas); sem cookie, vale o estado
compartilhado. O LLM só é usado com chave da OpenAI e sem LLM_FAKE; senão, a ordem sai pela regra.
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.rotas import agente
from app.rotas.agente import EstadoRotas
from app.salas import pos_dado_de, pre_dado_de, rotas_de

router = APIRouter(prefix="/rotas", tags=["rotas"])


class ProporRequest(BaseModel):
    """Corpo opcional de POST /api/rotas/propor.

    Attributes:
        max_paradas_por_equipe: Teto de segurança de paradas por equipe, de 1 a 20 (padrão
            agente.MAX_PARADAS_PADRAO, 12). O limite real é o turno.
    """

    max_paradas_por_equipe: int = Field(default=agente.MAX_PARADAS_PADRAO, ge=1, le=20)


class AprovarRequest(BaseModel):
    """Corpo opcional de POST /api/rotas/{orgao}/aprovar.

    Attributes:
        quem: Nome de quem aprova, gravado em `aprovada_por` (1 a 60 caracteres; padrão "gestor").
    """

    quem: str = Field(default="gestor", min_length=1, max_length=60)


class RefazerRequest(BaseModel):
    """Corpo opcional de POST /api/rotas/{orgao}/refazer.

    Attributes:
        motivo: Pedido do gestor em texto livre, até 500 caracteres; pode ser vazio. Só vai ao LLM, como dado,
            quando não é vazio e o LLM está em uso.
    """

    motivo: str = Field(default="", max_length=500)


def _estado(request: Request) -> EstadoRotas:
    """Devolve o estado das rotas do visitante: o da sala dele, ou o compartilhado."""
    return rotas_de(request)


def _usar_llm(request: Request) -> bool:
    """Diz se o agente usa o LLM: só com LLM_FAKE desligado e chave da OpenAI configurada."""
    s = request.app.state.services.settings
    return not s.llm_fake and bool(s.openai_api_key)


def _rota(request: Request, orgao: str) -> dict:
    """Devolve a rota do órgão no plano atual do visitante.

    Raises:
        HTTPException: 404 quando não há plano ou o órgão não tem rota nele.
    """
    rota = agente.rota_do_orgao(_estado(request), orgao)
    if rota is None:
        raise HTTPException(status_code=404, detail=f"não há rota para o órgão {orgao!r} no plano atual")
    return rota


@router.post("/propor")
async def propor(request: Request, body: ProporRequest | None = None) -> dict:
    """Monta as rotas de hoje a partir dos chamados abertos e reabertos e devolve o Plano.

    Substitui o plano anterior: todas as rotas voltam a "proposta", sem aprovação. Corpo opcional
    `{"max_paradas_por_equipe": 12}`.
    """
    body = body or ProporRequest()
    pre, estado = pre_dado_de(request), _estado(request)
    async with estado.lock:
        return await agente.propor(pre.store, pos_dado_de(request), estado, _usar_llm(request),
                                   body.max_paradas_por_equipe)


@router.get("")
async def ultimo(request: Request) -> dict:
    """Devolve o último Plano montado, ou `{"plano": null}` se ainda não há plano."""
    return _estado(request).plano or {"plano": None}


@router.post("/{orgao}/aprovar")
async def aprovar(orgao: str, request: Request, body: AprovarRequest | None = None) -> dict:
    """Marca como aprovada a rota da equipe do órgão (sigla, sem diferenciar maiúsculas) e devolve o Plano.

    Responde 404 se não há plano ou o órgão não tem rota nele. Corpo opcional `{"quem": "..."}`.
    """
    estado = _estado(request)
    async with estado.lock:
        return agente.aprovar(estado, _rota(request, orgao), (body or AprovarRequest()).quem)


@router.post("/{orgao}/refazer")
async def refazer(orgao: str, request: Request, body: RefazerRequest | None = None) -> dict:
    """Refaz a ordem da rota da equipe do órgão com as mesmas paradas e devolve o Plano.

    O pedido do gestor (`{"motivo": "..."}`, opcional) vai ao LLM como dado, quando o LLM está em uso. A rota volta com status "refeita"
    e sem aprovação. Responde 404 se não há plano ou o órgão não tem rota nele.
    """
    estado = _estado(request)
    async with estado.lock:
        return await agente.refazer(estado, _rota(request, orgao), (body or RefazerRequest()).motivo,
                                    _usar_llm(request))
