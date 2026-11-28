"""Operations of the pós-dado: run the judge, the operator's decisions, the crew's repair and the
bus verification that closes or reopens a ticket. All tickets are SIMULATED 1746.
"""

from dataclasses import dataclass
from datetime import datetime

from app.pos_dado.agente import JulgadorPosDado, abrir_chamado
from app.pos_dado.models import Chamado, Decisao, Marco, QualidadeReparo
from app.pos_dado.store import MemoryPosDadoStore
from app.pre_dado.db.store import PreDadoStore
from app.pre_dado.geo import Rota
from app.pre_dado.sim.mundo import Mundo


class ErroOperacao(ValueError):
    """A request that does not fit the current state (409/404 in the API)."""


@dataclass
class ResumoRodada:
    decisoes: list[Decisao]
    abertos: list[str]
    fechados: list[str]
    reabertos: list[str]
    aguardando: dict[str, str]  # chamado -> "k/5 passagens sem sinal"


async def rodar(pre: PreDadoStore, pos: MemoryPosDadoStore, usar_llm: bool) -> ResumoRodada:
    """Check repaired tickets against the buses, then judge the new occurrences."""
    fechados, reabertos, aguardando = await sincronizar_verificacao(pre, pos)
    decisoes = await JulgadorPosDado(pre, pos, usar_llm).julgar_pendentes()
    abertos = []
    for d in decisoes:
        if d.acao == "abrir_chamado" and d.resultado == "auto":
            oc = await pre.obter_ocorrencia(d.ocorrencia_id)
            ch = abrir_chamado(pos, oc, d.texto_chamado or "", quem="agente", motivo=d.motivo)
            await pre.vincular_chamado(oc.id, ch.id, ch.protocolo_1746)
            d.chamado_id = ch.id
            abertos.append(ch.id)
    return ResumoRodada(decisoes, abertos, fechados, reabertos, aguardando)


async def decidir_operador(pre: PreDadoStore, pos: MemoryPosDadoStore, id_decisao: str, confirmar: bool,
                           quem: str, nota: str | None) -> Decisao:
    d = pos.decisoes.get(id_decisao)
    if d is None:
        raise ErroOperacao("decisão não encontrada")
    if d.resultado != "pendente":
        raise ErroOperacao(f"decisão já resolvida ({d.resultado})")
    d.quem, d.nota_operador = f"operador:{quem}", nota
    if not confirmar:
        d.resultado = "rejeitado"
        return d
    oc = await pre.obter_ocorrencia(d.ocorrencia_id)
    if oc is None:
        raise ErroOperacao("ocorrência não existe mais")
    motivo = f"Confirmado pelo operador {quem}." + (f" Nota: {nota}" if nota else "")
    ch = abrir_chamado(pos, oc, d.texto_chamado or "", quem=f"operador:{quem}", motivo=motivo)
    await pre.vincular_chamado(oc.id, ch.id, ch.protocolo_1746)
    d.resultado, d.chamado_id = "confirmado", ch.id
    return d


def _consertar_no_mundo(mundo: Mundo, rota: Rota, ch: Chamado, raio_m: float) -> int:
    """SIMULATED repair: removes the hidden problems around the ticket from the answer key."""
    pos_m = rota.projetar(ch.lat, ch.lon)
    antes = len(mundo.problemas)
    mundo.problemas = [p for p in mundo.problemas
                       if abs(p.posicao_m - pos_m) > max(30.0, raio_m + p.extensao_m)]
    return antes - len(mundo.problemas)


async def dar_baixa(pre: PreDadoStore, pos: MemoryPosDadoStore, mundo: Mundo, rota: Rota, id_chamado: str,
                    qualidade: QualidadeReparo, quem: str) -> tuple[Chamado, int]:
    """The crew says it repaired. 'bom' removes the problem from the simulated world; 'malfeito'
    leaves it. Either way the ticket waits for the buses (pre-dado status em_verificacao)."""
    ch = pos.chamados.get(id_chamado)
    if ch is None:
        raise ErroOperacao("chamado não encontrado")
    if ch.status not in ("aberto", "reaberto"):
        raise ErroOperacao(f"chamado está '{ch.status}', não pode receber baixa")
    oc = await pre.obter_ocorrencia(ch.ocorrencia_id)
    removidos = _consertar_no_mundo(mundo, rota, ch, oc.raio_m if oc else 15.0) if qualidade == "bom" else 0
    agora = datetime.now()
    ch.status, ch.reparado_em, ch.reparo_qualidade = "reparado", agora, qualidade
    ch.linha_do_tempo.append(Marco(
        quando=agora, evento="baixa_da_equipe", quem=f"equipe:{quem}",
        detalhe=f"Equipe informou o reparo (SIMULADO: reparo {'bem feito' if qualidade == 'bom' else 'malfeito'}). "
                "Aguardando os ônibus confirmarem."))
    if oc is not None:
        oc.status, oc.passagens_sem_sinal_desde_reparo = "em_verificacao", 0
        await pre.salvar_ocorrencia(oc)
    return ch, removidos


async def sincronizar_verificacao(pre: PreDadoStore, pos: MemoryPosDadoStore) -> tuple[list[str], list[str], dict]:
    """Reads what the buses said about repaired tickets: 'sumiu' closes, signal back reopens."""
    fechados, reabertos, aguardando = [], [], {}
    for ch in pos.chamados.values():
        if ch.status != "reparado":
            continue
        oc = await pre.obter_ocorrencia(ch.ocorrencia_id)
        if oc is None:
            continue
        agora = datetime.now()
        if oc.status == "sumiu":
            ch.status, ch.fechado_em = "fechado", agora
            ch.linha_do_tempo.append(Marco(
                quando=agora, evento="fechado_pelos_onibus",
                detalhe=f"{oc.passagens_sem_sinal_desde_reparo} passagens de ônibus sem sinal desde o reparo."))
            fechados.append(ch.id)
        elif oc.status == "persistente":
            ch.status, ch.reaberturas = "reaberto", ch.reaberturas + 1
            ch.linha_do_tempo.append(Marco(
                quando=agora, evento="reaberto_pelos_onibus",
                detalhe=f"O sinal voltou depois do reparo: {oc.passagens_com_sinal} passagens com sinal, "
                        f"{oc.veiculos_distintos} ônibus. Reparo não resolveu (evidência para a fiscalização)."))
            reabertos.append(ch.id)
        else:
            aguardando[ch.id] = f"{oc.passagens_sem_sinal_desde_reparo}/5 passagens sem sinal"
    return fechados, reabertos, aguardando


def reaplicar_reparos(mundo: Mundo, rota: Rota, pos: MemoryPosDadoStore) -> int:
    """After a restart the answer key is read again from disk: redo the good repairs already
    reported, so a redeploy does not bring back a pothole the crew fixed (SIMULATED world)."""
    removidos = 0
    for ch in pos.chamados.values():
        if ch.reparo_qualidade == "bom" and ch.status in ("reparado", "fechado"):
            removidos += _consertar_no_mundo(mundo, rota, ch, 15.0)
    return removidos
