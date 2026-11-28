"""Route agent routes (contract: docs/contrato-rotas.md). Everything here is SIMULATED.

    POST /api/rotas/propor              the agent builds today's routes from open/reopened tickets
    GET  /api/rotas                     the last plan (or {"plano": null})
    POST /api/rotas/{orgao}/aprovar     manager approves that team's route
    POST /api/rotas/{orgao}/refazer     manager asks for another route for that team
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.rotas import agente
from app.rotas.agente import EstadoRotas
from app.salas import pos_dado_de, pre_dado_de, rotas_de

router = APIRouter(prefix="/rotas", tags=["rotas"])


class ProporRequest(BaseModel):
    max_paradas_por_equipe: int = Field(default=agente.MAX_PARADAS_PADRAO, ge=1, le=20)


class AprovarRequest(BaseModel):
    quem: str = Field(default="gestor", min_length=1, max_length=60)


class RefazerRequest(BaseModel):
    motivo: str = Field(default="", max_length=500)


def _estado(request: Request) -> EstadoRotas:
    return rotas_de(request)  # the visitor's own sala, or the shared state


def _usar_llm(request: Request) -> bool:
    s = request.app.state.services.settings
    return not s.llm_fake and bool(s.openai_api_key)


def _rota(request: Request, orgao: str) -> dict:
    rota = agente.rota_do_orgao(_estado(request), orgao)
    if rota is None:
        raise HTTPException(status_code=404, detail=f"não há rota para o órgão {orgao!r} no plano atual")
    return rota


@router.post("/propor")
async def propor(request: Request, body: ProporRequest | None = None) -> dict:
    body = body or ProporRequest()
    pre, estado = pre_dado_de(request), _estado(request)
    async with estado.lock:
        return await agente.propor(pre.store, pos_dado_de(request), estado, _usar_llm(request),
                                   body.max_paradas_por_equipe)


@router.get("")
async def ultimo(request: Request) -> dict:
    return _estado(request).plano or {"plano": None}


@router.post("/{orgao}/aprovar")
async def aprovar(orgao: str, request: Request, body: AprovarRequest | None = None) -> dict:
    estado = _estado(request)
    async with estado.lock:
        return agente.aprovar(estado, _rota(request, orgao), (body or AprovarRequest()).quem)


@router.post("/{orgao}/refazer")
async def refazer(orgao: str, request: Request, body: RefazerRequest | None = None) -> dict:
    estado = _estado(request)
    async with estado.lock:
        return await agente.refazer(estado, _rota(request, orgao), (body or RefazerRequest()).motivo,
                                    _usar_llm(request))
