"""Rotas do pós-dado: a fila do agente, as decisões do operador e o ciclo do chamado.

    POST /api/pos-dado/dia                        simula um dia (pré-dado) e roda o pós-dado
    POST /api/pos-dado/rodar                      confere os chamados reparados e julga as ocorrências novas
    GET  /api/pos-dado/fila                       decisões esperando o operador
    GET  /api/pos-dado/decisoes                   todas as decisões (trilha de auditoria)
    POST /api/pos-dado/decisoes/{id}/confirmar    o operador confirma: abre o chamado
    POST /api/pos-dado/decisoes/{id}/rejeitar     o operador rejeita
    GET  /api/pos-dado/chamados                   chamados do 1746 SIMULADO, na ordem de trabalho
    GET  /api/pos-dado/chamados/{id}              um chamado, sua linha do tempo e sua ocorrência
    POST /api/pos-dado/chamados/{id}/baixa        a equipe informa o reparo (bom | malfeito, SIMULADO)
    GET  /api/pos-dado/painel                     números para o gestor
    POST /api/pos-dado/reiniciar                  limpa pré-dado e pós-dado e restaura o gabarito
    POST /api/pos-dado/teste-llm                  uma mensagem ao modelo do julgamento: a chave funciona?

Cada visitante com cookie tem a sua sala (`app.salas`); sem cookie, as rotas usam o estado
compartilhado do app. Nenhuma tela do repositório chama /rodar nem /teste-llm diretamente: /rodar
é chamada por dentro de /dia, e /teste-llm só aparece nos testes.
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
    """Devolve o store do pós-dado da sala do visitante, ou o compartilhado quando não há sala."""
    return pos_dado_de(request)


def _usar_llm(request: Request) -> bool:
    """Diz se o julgamento usa o LLM: só com LLM_FAKE desligado e OPENAI_API_KEY configurada."""
    s = request.app.state.services.settings
    return not s.llm_fake and bool(s.openai_api_key)


def _rodada(r: servico.ResumoRodada) -> dict:
    """Converte o resumo da rodada no JSON das rotas /rodar e /dia, com o aviso de SIMULADO."""
    return {
        "simulado": True, "aviso": AVISO,
        "decisoes": [d.model_dump(mode="json") for d in r.decisoes],
        "chamados_abertos": r.abertos, "chamados_fechados": r.fechados,
        "chamados_reabertos": r.reabertos, "aguardando_onibus": r.aguardando,
    }


class OperadorRequest(BaseModel):
    """Corpo de confirmar/rejeitar.

    Attributes:
        quem: nome do operador (1 a 60 caracteres); vira "operador:<nome>" na decisão.
        nota: nota livre do operador, até 500 caracteres.
    """

    quem: str = Field(default="operador", min_length=1, max_length=60)
    nota: str | None = Field(default=None, max_length=500)


class BaixaRequest(BaseModel):
    """Corpo da baixa da equipe.

    Attributes:
        qualidade: "bom" tira o problema do gabarito simulado; "malfeito" deixa (SIMULADO).
        quem: nome da equipe (1 a 60 caracteres); vira "equipe:<nome>" na linha do tempo.
    """

    qualidade: QualidadeReparo = "bom"
    quem: str = Field(default="equipe", min_length=1, max_length=60)


@router.post("/rodar")
async def rodar(request: Request) -> dict:
    """Roda o pós-dado sem simular um dia: confere os chamados reparados e julga as ocorrências pendentes.

    Segura o lock do pré-dado enquanto roda e grava o store do pós-dado no fim. Devolve as
    decisões da rodada, os ids dos chamados abertos, fechados e reabertos e, para cada chamado
    reparado que ainda espera os ônibus, o texto "k/5 passagens sem sinal".
    Também é chamada por dentro de /dia.
    """
    pre = pre_dado_de(request)
    async with pre.lock:
        r = await servico.rodar(pre.store, _pos(request), _usar_llm(request))
        await _pos(request).sincronizar()
    return _rodada(r)


@router.post("/dia")
async def dia(request: Request, body: DiaRequest | None = None) -> dict:
    """Um botão para a demonstração: simula um dia de ônibus e depois roda o pós-dado sobre o que eles acharam.

    Aceita o mesmo corpo de /api/pre-dado (`DiaRequest`); sem corpo, usa os valores padrão.
    Responde 409 se já houver um dia sendo processado. Devolve {"pre_dado": resumo do dia,
    "pos_dado": resultado de /rodar}.
    """
    pre_resp = await simular_um_dia(body or DiaRequest(), request)
    pos = await rodar(request)
    return {"pre_dado": pre_resp.model_dump(mode="json"), "pos_dado": pos}


@router.get("/fila")
async def fila(request: Request) -> dict:
    """Lista as decisões pendentes, que esperam o operador, com a ocorrência e o impacto nos ônibus.

    Cada item traz a decisão, a ocorrência do pré-dado (None se não existir mais) e as viagens
    por dia útil e linhas do trecho pelo GTFS da SMTR.
    """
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
    """Lista todas as decisões (trilha de auditoria), da mais recente para a mais antiga.

    Com `ocorrencia`, filtra pelo id da ocorrência.
    """
    rows = [d for d in _pos(request).decisoes.values() if ocorrencia is None or d.ocorrencia_id == ocorrencia]
    return {"total": len(rows), "decisoes": [d.model_dump(mode="json") for d in reversed(rows)]}


async def _operador(request: Request, id_decisao: str, confirmar: bool, body: OperadorRequest) -> dict:
    """Aplica a resposta do operador sob o lock do pré-dado, grava o store e devolve a decisão.

    Args:
        request: requisição, de onde vêm a sala e os stores.
        id_decisao: id da decisão pendente.
        confirmar: True para abrir o chamado; False para rejeitar.
        body: nome do operador e nota.

    Returns:
        {"decisao": decisão atualizada, "aviso": aviso de SIMULADO}.

    Raises:
        HTTPException: 409 quando `servico.decidir_operador` levanta `ErroOperacao`.
    """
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
    """O operador confirma a decisão pendente: abre o chamado do 1746 SIMULADO e o liga à ocorrência.

    Devolve a decisão com resultado "confirmado" e o `chamado_id`. Responde 409 se a decisão não
    existe, já foi resolvida ou a ocorrência não existe mais.
    """
    return await _operador(request, id_decisao, True, body or OperadorRequest())


@router.post("/decisoes/{id_decisao}/rejeitar")
async def rejeitar(id_decisao: str, request: Request, body: OperadorRequest | None = None) -> dict:
    """O operador rejeita a decisão pendente; nenhum chamado é aberto.

    Devolve a decisão com resultado "rejeitado". Uma ocorrência rejeitada não volta a ser julgada.
    Responde 409 se a decisão não existe ou já foi resolvida.
    """
    return await _operador(request, id_decisao, False, body or OperadorRequest())


@router.get("/chamados")
async def chamados(request: Request, status: str | None = None) -> dict:
    """Lista os chamados do 1746 SIMULADO na ordem de trabalho da equipe.

    Ordem: reabertos, abertos, reparados e fechados; dentro de cada status, prazo mais curto
    primeiro (sem prazo vai para o fim) e depois mais viagens de ônibus por dia útil no trecho.
    Com `status`, filtra por "aberto", "reparado", "fechado" ou "reaberto".
    """
    rows = [c for c in _pos(request).chamados.values() if status is None or c.status == status]
    # Ordem de trabalho decidida pelo dono da frente (cofre: "Estado do código do pós-dado", Prioridade):
    # reabertos, depois abertos; prazo mais curto; depois o trecho com mais viagens de ônibus.
    ordem = {"reaberto": 0, "aberto": 1, "reparado": 2, "fechado": 3}
    rows.sort(key=lambda c: (ordem[c.status], c.prazo_em or date.max, -(c.viagens_dia_util or 0)))
    return {"total": len(rows), "chamados": [c.model_dump(mode="json") for c in rows], "aviso": AVISO,
            "ordem": "reabertos, depois prazo mais curto, depois mais viagens de ônibus/dia no trecho"}


@router.get("/chamados/{id_chamado}")
async def chamado(id_chamado: str, request: Request) -> dict:
    """Devolve um chamado com a linha do tempo, a ocorrência do pré-dado e as decisões sobre ela.

    A ocorrência vem None se não existir mais. Responde 404 se o chamado não existe.
    """
    ch = _pos(request).chamados.get(id_chamado)
    if ch is None:
        raise HTTPException(status_code=404, detail="chamado não encontrado")
    oc = await pre_dado_de(request).store.obter_ocorrencia(ch.ocorrencia_id)
    return {"chamado": ch.model_dump(mode="json"), "ocorrencia": oc.model_dump(mode="json") if oc else None,
            "decisoes": [d.model_dump(mode="json") for d in _pos(request).decisoes_da_ocorrencia(ch.ocorrencia_id)],
            "aviso": AVISO}


@router.post("/chamados/{id_chamado}/baixa")
async def baixa(id_chamado: str, request: Request, body: BaixaRequest | None = None) -> dict:
    """A equipe informa o reparo (SIMULADO): o chamado vira "reparado" e espera os ônibus confirmarem.

    "bom" tira o problema do gabarito simulado; "malfeito" deixa, e o chamado é reaberto numa
    rodada seguinte se o pré-dado marcar a ocorrência como "persistente". Devolve o chamado e quantos problemas saíram do gabarito. Responde 409 se o
    chamado não existe ou não está aberto nem reaberto.
    """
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
    """Devolve os números do painel do gestor.

    Traz chamados por status, a proporção no prazo (entre os chamados com prazo: o fechado até a
    data limite, ou o ainda não fechado cuja data limite não passou; None sem chamados com prazo), a
    meta da Seconserva, o tamanho da fila do operador, decisões por ação, quantas decisões
    tiveram trava e o total de reaberturas.
    """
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
        # meta da Seconserva: 90% dos buracos no prazo (cofre: "Seconserva - Relatório de Gestão 2024")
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
    """Reinicia a demonstração da sala: apaga ocorrências, chamados e decisões e recarrega o gabarito do disco.

    Também esquece o último dia simulado e o normal aprendido do pré-dado. Devolve {"ok": true}.
    """
    pre = pre_dado_de(request)
    async with pre.lock:
        await pre.store.limpar()
        pre.ultimo_dia, pre.mundo, pre.normal = None, carregar_mundo(), None
        await _pos(request).limpar()
    return {"ok": True}



class TesteLLMRequest(BaseModel):
    """Corpo de /teste-llm: uma mensagem de 1 a 300 caracteres."""

    mensagem: str = Field(min_length=1, max_length=300)


# Rota pública: um teste a cada 2 s para todo o app, para um laço não esgotar a chave.
_ultimo_teste = 0.0


@router.post("/teste-llm")
async def teste_llm(request: Request, body: TesteLLMRequest) -> dict:
    """Manda uma mensagem curta ao mesmo papel de modelo do julgamento para testar a conexão com o LLM.

    Ferramenta de diagnóstico: diz se o agente está no LLM ou nas regras fixas e, se estiver no
    LLM, devolve modelo, resposta, tokens de entrada e saída e o tempo em ms. Com LLM_FAKE ligado
    ou sem chave, devolve ok=false sem chamar o modelo. Responde 429 se o último teste foi há menos
    de 2 s. Se o modelo falhar (ou passar de 30 s), devolve ok=false com o tipo da exceção e até 160
    caracteres da mensagem, com os trechos no formato "sk-..." mascarados.
    """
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
    except Exception as exc:  # a mensagem do provedor pode citar a chave: mascara "sk-..." e corta em 160
        erro = re.sub(r"sk-[A-Za-z0-9_\-]+", "sk-…", str(exc))[:160]
        return {"ok": False, "erro": f"{type(exc).__name__}: {erro}", **estado}
    return {"ok": True, "modelo": r.model, "resposta": r.text, "tokens_entrada": r.tokens_in,
            "tokens_saida": r.tokens_out, "ms": int((time.perf_counter() - inicio) * 1000), **estado}
