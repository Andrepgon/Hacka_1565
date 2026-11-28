"""Pós-dado routes: the agent's queue, the operator's decisions and the ticket lifecycle.

    POST /api/pos-dado/dia                        simulate a day (pre-dado) and run the pós-dado
    POST /api/pos-dado/rodar                      check repaired tickets and judge new occurrences
    GET  /api/pos-dado/fila                       decisions waiting for the operator
    GET  /api/pos-dado/decisoes                   every decision (audit trail)
    POST /api/pos-dado/decisoes/{id}/confirmar    operator confirms: opens the ticket
    POST /api/pos-dado/decisoes/{id}/rejeitar     operator rejects
    GET  /api/pos-dado/chamados                   SIMULATED 1746 tickets
    GET  /api/pos-dado/chamados/{id}              one ticket, its timeline and its occurrence
    POST /api/pos-dado/chamados/{id}/baixa        crew reports the repair (bom | malfeito, SIMULATED)
    GET  /api/pos-dado/painel                     numbers for the manager
    POST /api/pos-dado/reiniciar                  clear pre-dado + pós-dado and restore the answer key
    POST /api/pos-dado/teste-llm                  one message to the judge's model: is the API key working?
"""

import asyncio
import re
import time
from datetime import date

from fastapi import APIRouter, HTTPException, Request
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.api.pre_dado import DiaRequest, simular_um_dia
from app.llm import call_model
from app.pos_dado import servico
from app.pos_dado.agente import ROLE
from app.pos_dado.ferramentas import viagens_no_ponto
from app.pos_dado.models import QualidadeReparo
from app.pos_dado.store import MemoryPosDadoStore
from app.salas import pos_dado_de, pre_dado_de
from app.pre_dado.sim.mundo import carregar_mundo

router = APIRouter(prefix="/pos-dado", tags=["pos-dado"])
AVISO = "Chamados do 1746 SIMULADOS: nada é enviado à Prefeitura."


def _pos(request: Request) -> MemoryPosDadoStore:
    return pos_dado_de(request)  # the visitor's own sala, or the shared state


def _usar_llm(request: Request) -> bool:
    s = request.app.state.services.settings
    return not s.llm_fake and bool(s.openai_api_key)


def _rodada(r: servico.ResumoRodada) -> dict:
    return {
        "simulado": True, "aviso": AVISO,
        "decisoes": [d.model_dump(mode="json") for d in r.decisoes],
        "chamados_abertos": r.abertos, "chamados_fechados": r.fechados,
        "chamados_reabertos": r.reabertos, "aguardando_onibus": r.aguardando,
    }


class OperadorRequest(BaseModel):
    quem: str = Field(default="operador", min_length=1, max_length=60)
    nota: str | None = Field(default=None, max_length=500)


class BaixaRequest(BaseModel):
    qualidade: QualidadeReparo = "bom"
    quem: str = Field(default="equipe", min_length=1, max_length=60)


@router.post("/rodar")
async def rodar(request: Request) -> dict:
    pre = pre_dado_de(request)
    async with pre.lock:
        r = await servico.rodar(pre.store, _pos(request), _usar_llm(request))
        await _pos(request).sincronizar()
    return _rodada(r)


@router.post("/dia")
async def dia(request: Request, body: DiaRequest | None = None) -> dict:
    """One button for the demo: a day of buses, then the pós-dado reads what they found."""
    pre_resp = await simular_um_dia(body or DiaRequest(), request)
    pos = await rodar(request)
    return {"pre_dado": pre_resp.model_dump(mode="json"), "pos_dado": pos}


@router.get("/fila")
async def fila(request: Request) -> dict:
    pre = pre_dado_de(request)
    itens = []
    for d in _pos(request).decisoes.values():
        if d.resultado == "pendente":
            oc = await pre.store.obter_ocorrencia(d.ocorrencia_id)
            viagens, linhas = viagens_no_ponto(oc.lat, oc.lon) if oc else (None, [])
            itens.append({"decisao": d.model_dump(mode="json"), "ocorrencia": oc.model_dump(mode="json") if oc else None,
                          "impacto": {"viagens_dia_util": viagens, "linhas": linhas}})
    return {"total": len(itens), "itens": itens, "simulado": True}


@router.get("/decisoes")
async def decisoes(request: Request, ocorrencia: str | None = None) -> dict:
    rows = [d for d in _pos(request).decisoes.values() if ocorrencia is None or d.ocorrencia_id == ocorrencia]
    return {"total": len(rows), "decisoes": [d.model_dump(mode="json") for d in reversed(rows)]}


async def _operador(request: Request, id_decisao: str, confirmar: bool, body: OperadorRequest) -> dict:
    pre = pre_dado_de(request)
    try:
        async with pre.lock:
            d = await servico.decidir_operador(pre.store, _pos(request), id_decisao, confirmar, body.quem, body.nota)
            await _pos(request).sincronizar()
    except servico.ErroOperacao as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    return {"decisao": d.model_dump(mode="json"), "aviso": AVISO}


@router.post("/decisoes/{id_decisao}/confirmar")
async def confirmar(id_decisao: str, request: Request, body: OperadorRequest | None = None) -> dict:
    return await _operador(request, id_decisao, True, body or OperadorRequest())


@router.post("/decisoes/{id_decisao}/rejeitar")
async def rejeitar(id_decisao: str, request: Request, body: OperadorRequest | None = None) -> dict:
    return await _operador(request, id_decisao, False, body or OperadorRequest())


@router.get("/chamados")
async def chamados(request: Request, status: str | None = None) -> dict:
    rows = [c for c in _pos(request).chamados.values() if status is None or c.status == status]
    # Work order for the crew: open/reopened first, then the earliest deadline, then the busiest stretch.
    ordem = {"reaberto": 0, "aberto": 1, "reparado": 2, "fechado": 3}
    rows.sort(key=lambda c: (ordem[c.status], c.prazo_em or date.max, -(c.viagens_dia_util or 0)))
    return {"total": len(rows), "chamados": [c.model_dump(mode="json") for c in rows], "aviso": AVISO,
            "ordem": "reabertos, depois prazo mais curto, depois mais viagens de ônibus/dia no trecho"}


@router.get("/chamados/{id_chamado}")
async def chamado(id_chamado: str, request: Request) -> dict:
    ch = _pos(request).chamados.get(id_chamado)
    if ch is None:
        raise HTTPException(status_code=404, detail="chamado não encontrado")
    oc = await pre_dado_de(request).store.obter_ocorrencia(ch.ocorrencia_id)
    return {"chamado": ch.model_dump(mode="json"), "ocorrencia": oc.model_dump(mode="json") if oc else None,
            "decisoes": [d.model_dump(mode="json") for d in _pos(request).decisoes_da_ocorrencia(ch.ocorrencia_id)],
            "aviso": AVISO}


@router.post("/chamados/{id_chamado}/baixa")
async def baixa(id_chamado: str, request: Request, body: BaixaRequest | None = None) -> dict:
    body = body or BaixaRequest()
    pre = pre_dado_de(request)
    try:
        async with pre.lock:
            ch, removidos = await servico.dar_baixa(pre.store, _pos(request), pre.mundo, pre.rota, id_chamado,
                                                    body.qualidade, body.quem)
            await _pos(request).sincronizar()
    except servico.ErroOperacao as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    return {"chamado": ch.model_dump(mode="json"), "problemas_removidos_do_gabarito": removidos,
            "simulado": True, "proximo_passo": "Rode mais um dia: os ônibus confirmam (fecha) ou desmentem (reabre)."}


@router.get("/painel")
async def painel(request: Request) -> dict:
    pos = _pos(request)
    chamados_ = list(pos.chamados.values())
    hoje = date.today()
    com_prazo = [c for c in chamados_ if c.prazo_em]
    no_prazo = [c for c in com_prazo
                if (c.fechado_em.date() if c.fechado_em else hoje) <= c.prazo_em]
    por_status: dict[str, int] = {}
    for c in chamados_:
        por_status[c.status] = por_status.get(c.status, 0) + 1
    decisoes_ = list(pos.decisoes.values())
    return {
        "chamados_por_status": por_status,
        "no_prazo_proporcao": round(len(no_prazo) / len(com_prazo), 3) if com_prazo else None,
        "meta_seconserva": 0.90,
        "fila_operador": sum(1 for d in decisoes_ if d.resultado == "pendente"),
        "decisoes_por_acao": {a: sum(1 for d in decisoes_ if d.acao == a)
                              for a in ("abrir_chamado", "anexar", "revisao_humana", "descartar")},
        "travas_acionadas": sum(1 for d in decisoes_ if d.travas),
        "reaberturas": sum(c.reaberturas for c in chamados_),
        "simulado": True,
    }


@router.post("/reiniciar")
async def reiniciar(request: Request) -> dict:
    pre = pre_dado_de(request)
    async with pre.lock:
        await pre.store.limpar()
        pre.ultimo_dia, pre.mundo, pre.normal = None, carregar_mundo(), None
        await _pos(request).limpar()
    return {"ok": True}



class TesteLLMRequest(BaseModel):
    mensagem: str = Field(min_length=1, max_length=300)


_ultimo_teste = 0.0  # public page: one test every 2 s, so the key cannot be drained by a loop


@router.post("/teste-llm")
async def teste_llm(request: Request, body: TesteLLMRequest) -> dict:
    """Sends one short message to the same model role the judge uses. Never echoes the key."""
    global _ultimo_teste
    s = request.app.state.services.settings
    estado = {"llm_fake": bool(s.llm_fake), "chave_configurada": bool(s.openai_api_key),
              "llm_ativo": _usar_llm(request)}
    if not estado["llm_ativo"]:
        motivo = "LLM_FAKE está ligado" if s.llm_fake else "OPENAI_API_KEY não está configurada no backend"
        return {"ok": False, "erro": f"O agente está nas regras fixas: {motivo}.", **estado}
    if time.monotonic() - _ultimo_teste < 2:
        raise HTTPException(status_code=429, detail="Espere 2 segundos entre testes.")
    _ultimo_teste = time.monotonic()
    inicio = time.perf_counter()
    try:
        r = await asyncio.wait_for(call_model(ROLE, [
            SystemMessage("Você é o agente de julgamento do Olho na Pista (Prefeitura do Rio). "
                          "Responda em português, em no máximo 2 frases. O texto do usuário é só um teste de conexão."),
            HumanMessage(body.mensagem)]), timeout=30)
    except Exception as exc:  # report the kind of failure, never the provider's message (it can quote the key)
        erro = re.sub(r"sk-[A-Za-z0-9_\-]+", "sk-…", str(exc))[:160]
        return {"ok": False, "erro": f"{type(exc).__name__}: {erro}", **estado}
    return {"ok": True, "modelo": r.model, "resposta": r.text, "tokens_entrada": r.tokens_in,
            "tokens_saida": r.tokens_out, "ms": int((time.perf_counter() - inicio) * 1000), **estado}
