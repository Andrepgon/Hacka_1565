"""Pre-dado routes: run a simulated day, read occurrences and their evidence.

    GET  /api/pre-dado/mundo                 route, traffic lights, answer key (SIMULATED)
    PUT  /api/pre-dado/mundo                 replace the answer key (results change with it)
    GET  /api/pre-dado/viagem?seed=1         one trip: series, frames and signal events
    POST /api/pre-dado/dias                  simulate a day and let the perception agent write rows
    GET  /api/pre-dado/ocorrencias           the rows the pos-dado reads
    GET  /api/pre-dado/ocorrencias/{id}      one row plus its daily history
    POST /api/pre-dado/ocorrencias/{id}/revisao  human check from "Na rua": confirm or discard the row
    GET  /api/pre-dado/capturas/{id}         evidence: a camera frame and what was detected in it
    GET  /api/pre-dado/eventos/{id}          evidence: a signal event and its stretch of the series
    GET  /api/pre-dado/imagens/{arquivo}     image bank
    POST /api/pre-dado/reiniciar             delete what this pipeline simulated
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.pre_dado.agente.enderecos import geocodificador_oficial
from app.pre_dado.agente.percepcao import ResumoDia
from app.pre_dado.db.postgres import PostgresPreDadoStore
from app.pre_dado.db.store import MemoryPreDadoStore, PreDadoStore
from app.pre_dado.geo import Rota, carregar_rota
from app.pre_dado.pipeline import Placar, normal_do_mundo, rodar_dia
from app.pre_dado.revisao import Revisao, RevisaoNaoPermitida, registrar_revisao
from app.pre_dado.sinal.detector import NormalDoTrecho, detectar_eventos
from app.pre_dado.sim.mundo import ROTA_PADRAO, BancoImagens, Mundo, carregar_banco, carregar_mundo
from app.pre_dado.sim.viagem import simular_viagem
from app.pre_dado.visao.detector import DetectorModelo, DetectorSimulado, DetectorVisao
from app.salas import pre_dado_de
from app.settings import Settings

log = logging.getLogger(__name__)
router = APIRouter(prefix="/pre-dado", tags=["pre-dado"])


@dataclass
class PreDado:
    """Everything the pre-dado needs, built once by create_app()."""

    mundo: Mundo
    rota: Rota
    banco: BancoImagens
    detector: DetectorVisao
    store: PreDadoStore
    store_fallback: str = ""
    normal: NormalDoTrecho | None = None
    ultimo_dia: date | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def normal_do_trecho(self) -> NormalDoTrecho:
        if self.normal is None:
            self.normal = normal_do_mundo(self.mundo, self.rota, self.banco)
        return self.normal


def montar_pre_dado(settings: Settings, store: PreDadoStore | None = None) -> PreDado:
    banco = carregar_banco()
    imagens_prontas = bool(banco._info) and all(banco.existe(a) for a in banco._info)
    usar_modelo = not settings.llm_fake and bool(settings.openai_api_key) and imagens_prontas
    detector: DetectorVisao = DetectorModelo(banco) if usar_modelo else DetectorSimulado(banco)
    if store is None:
        store = PostgresPreDadoStore(settings.database_url) if settings.database_url else MemoryPreDadoStore()
    return PreDado(mundo=carregar_mundo(), rota=carregar_rota(ROTA_PADRAO), banco=banco, detector=detector, store=store)


async def iniciar_pre_dado(pre: PreDado) -> None:
    """Called at boot. A database that fails must not keep the app down."""
    try:
        await pre.store.init()
    except Exception as exc:
        failed = type(pre.store).__name__
        log.error("pre-dado store %s failed at boot (%s); using memory", failed, type(exc).__name__)
        pre.store, pre.store_fallback = MemoryPreDadoStore(), f"{failed} failed at boot; using memory"


def _pre(request: Request) -> PreDado:
    return pre_dado_de(request)  # the visitor's own sala, or the shared state


class DiaRequest(BaseModel):
    data: date | None = None  # default: the day after the last one simulated
    viagens: int = Field(default=12, ge=2, le=40)
    seed: int | None = Field(default=None, ge=0, le=10_000)
    enderecos: bool = True  # look up street and neighbourhood in the city's official layer


class DiaResponse(BaseModel):
    resumo: ResumoDia
    placar: Placar
    simulado: bool = True


@router.get("/mundo")
async def mundo(request: Request) -> dict:
    pre = _pre(request)
    fim = min(pre.mundo.extensao_m, pre.rota.comprimento_m)
    passo = 25.0
    tracado = [pre.rota.ponto(i * passo) for i in range(int(fim // passo) + 1)]

    def ponto(posicao_m: float) -> dict:
        lat, lon = pre.rota.ponto(posicao_m)
        return {"posicao_m": posicao_m, "lat": lat, "lon": lon}

    return {
        "simulado": True,
        "aviso": "Mundo SIMULADO. O gabarito é usado só pelo simulador e pelo placar.",
        "rota": {"linha": pre.rota.linha, "nome": pre.rota.nome, "extensao_m": fim,
                 "fonte": "GTFS SMTR, Prefeitura do Rio de Janeiro",
                 "pontos": [[round(la, 6), round(lo, 6)] for la, lo in tracado]},
        "semaforos": [ponto(s.posicao_m) for s in pre.mundo.semaforos],
        "lombadas_conhecidas": [ponto(lomb.posicao_m) for lomb in pre.mundo.lombadas if lomb.conhecida],
        "gabarito": {
            "problemas": [{**p.model_dump(), **ponto(p.posicao_m)} for p in pre.mundo.problemas],
            "semaforos_apagados": [ponto(s.posicao_m) for s in pre.mundo.semaforos if s.apagado],
            "lombadas_nao_cadastradas": [ponto(lomb.posicao_m) for lomb in pre.mundo.lombadas if not lomb.conhecida],
        },
        "detector_visao": pre.detector.nome,
        "store": pre.store_fallback or type(pre.store).__name__,
    }


@router.put("/mundo")
async def trocar_mundo(novo: Mundo, request: Request) -> dict:
    """Replace the answer key. The next simulated day runs on the new world."""
    pre = _pre(request)
    try:
        for p in novo.problemas:
            p.id_subtipo  # raises KeyError for a label outside the closed list
    except KeyError as exc:
        raise HTTPException(status_code=422, detail=f"rótulo fora da lista fechada: {exc.args[0]}") from None
    async with pre.lock:
        pre.mundo, pre.normal = novo, None
    return {"ok": True, "problemas": len(novo.problemas)}


@router.get("/viagem")
async def viagem(request: Request, seed: int = 1) -> dict:
    """One simulated trip with its signal events: the data behind the "Uma viagem" screen."""
    pre = _pre(request)
    if not 0 <= seed <= 10_000:
        raise HTTPException(status_code=422, detail="seed fora do intervalo")
    trip = simular_viagem(pre.mundo, pre.rota, pre.banco, id_veiculo="SIM-001", id_linha=pre.rota.linha or "867",
                          inicio=datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=9), seed=seed)
    normal = pre.normal_do_trecho()
    eventos = detectar_eventos(
        trip, normal,
        lombadas_conhecidas_m=[lomb.posicao_m for lomb in pre.mundo.lombadas if lomb.conhecida],
        semaforos_m=[s.posicao_m for s in pre.mundo.semaforos],
    )
    celulas = sorted(normal.vertical_p95)
    return {
        "simulado": True,
        "viagem": trip.model_dump(mode="json"),
        "eventos": [e.model_dump(mode="json") for e in eventos],
        "normal": {"celula_m": normal.celula_m,
                   "vertical_p95": [round(normal.vertical_p95[c], 3) for c in celulas],
                   "velocidade_p50": [round(normal.velocidade_p50[c], 1) for c in celulas]},
    }


@router.post("/dias", response_model=DiaResponse)
async def simular_um_dia(body: DiaRequest, request: Request) -> DiaResponse:
    pre = _pre(request)
    if pre.lock.locked():
        raise HTTPException(status_code=409, detail="já existe um dia sendo processado")
    async with pre.lock:
        dia = body.data or ((pre.ultimo_dia + timedelta(days=1)) if pre.ultimo_dia else date.today())
        seed = body.seed if body.seed is not None else dia.toordinal() % 10_000
        geocodificar = geocodificador_oficial(request.app.state.services.http) if body.enderecos else None
        resumo, placar = await rodar_dia(
            mundo=pre.mundo, rota=pre.rota, banco=pre.banco, detector=pre.detector, store=pre.store,
            dia=dia, viagens=body.viagens, seed=seed, geocodificar=geocodificar, normal=pre.normal_do_trecho(),
        )
        pre.ultimo_dia = dia
    return DiaResponse(resumo=resumo, placar=placar)


@router.get("/ocorrencias")
async def ocorrencias(request: Request, status: str | None = None, score_min: float = 0.0) -> dict:
    rows = await _pre(request).store.listar_ocorrencias()
    rows = [o for o in rows if (status is None or o.status == status) and o.score >= score_min]
    rows.sort(key=lambda o: o.score, reverse=True)
    return {"total": len(rows), "ocorrencias": [o.model_dump(mode="json") for o in rows]}


@router.get("/ocorrencias/{id_ocorrencia}")
async def ocorrencia(id_ocorrencia: str, request: Request) -> dict:
    store = _pre(request).store
    oc = await store.obter_ocorrencia(id_ocorrencia)
    if oc is None:
        raise HTTPException(status_code=404, detail="ocorrência não encontrada")
    return {"ocorrencia": oc.model_dump(mode="json"), "historico": await store.listar_historico(id_ocorrencia)}


@router.post("/ocorrencias/{id_ocorrencia}/revisao")
async def revisar_ocorrencia(id_ocorrencia: str, body: Revisao, request: Request) -> dict:
    """Human check from the "Na rua" screen: the problem is there (confirm) or the agent was wrong (discard)."""
    try:
        oc = await registrar_revisao(_pre(request).store, id_ocorrencia, body)
    except RevisaoNaoPermitida as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    if oc is None:
        raise HTTPException(status_code=404, detail="ocorrência não encontrada")
    return {"ocorrencia": oc.model_dump(mode="json")}


@router.get("/capturas/{id_captura}")
async def captura(id_captura: str, request: Request) -> dict:
    cap = await _pre(request).store.obter_captura(id_captura)
    if cap is None:
        raise HTTPException(status_code=404, detail="captura não encontrada")
    return cap.model_dump(mode="json")


@router.get("/eventos/{id_evento}")
async def evento(id_evento: str, request: Request) -> dict:
    ev = await _pre(request).store.obter_evento(id_evento)
    if ev is None:
        raise HTTPException(status_code=404, detail="evento não encontrado")
    return ev.model_dump(mode="json")


@router.get("/imagens/{arquivo}")
async def imagem(arquivo: str, request: Request) -> FileResponse:
    banco = _pre(request).banco
    if arquivo not in banco._info or not banco.existe(arquivo):
        raise HTTPException(status_code=404, detail="imagem não encontrada")
    return FileResponse(banco.caminho(arquivo))


@router.post("/reiniciar")
async def reiniciar(request: Request) -> dict:
    """Delete what this pipeline simulated (rows from other sources stay)."""
    pre = _pre(request)
    async with pre.lock:
        await pre.store.limpar()
        pre.ultimo_dia = None
    return {"ok": True}
