"""Operações do ciclo do chamado no pós-dado.

Rodar o julgamento, aplicar a decisão do operador, registrar a baixa da equipe e ler a
verificação pelos ônibus, que fecha ou reabre o chamado. Todo chamado é do 1746 SIMULADO.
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
    """Pedido que não cabe no estado atual (decisão ou chamado inexistente, ou já resolvido).

    A API (`app/api/pos_dado.py`) responde 409 com a mensagem da exceção.
    """


@dataclass
class ResumoRodada:
    """O que uma rodada do pós-dado fez.

    Attributes:
        decisoes: decisões gravadas nesta rodada, na ordem das ocorrências.
        abertos: ids dos chamados abertos automaticamente nesta rodada.
        fechados: ids dos chamados fechados pelos ônibus.
        reabertos: ids dos chamados reabertos pelos ônibus.
        aguardando: chamado reparado -> texto "k/5 passagens sem sinal" enquanto os ônibus não
            confirmam nem desmentem o reparo.
    """

    decisoes: list[Decisao]
    abertos: list[str]
    fechados: list[str]
    reabertos: list[str]
    aguardando: dict[str, str]


async def rodar(pre: PreDadoStore, pos: MemoryPosDadoStore, usar_llm: bool) -> ResumoRodada:
    """Roda uma rodada do pós-dado e devolve o resumo.

    Primeiro confere os chamados reparados contra o que os ônibus viram
    (`sincronizar_verificacao`). Depois julga as ocorrências pendentes e, para cada decisão
    "abrir_chamado" com resultado "auto", abre o chamado e o liga na linha do pré-dado
    (`vincular_chamado`). Não persiste o store: quem chama faz `pos.sincronizar()`.

    Args:
        pre: store do pré-dado.
        pos: store do pós-dado.
        usar_llm: True para julgar com o LLM; False para só `regras-v1`.

    Returns:
        O resumo da rodada.
    """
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
    """Aplica a resposta do operador a uma decisão pendente e devolve a decisão atualizada.

    Rejeitar só marca a decisão como "rejeitado". Confirmar abre o chamado com o texto da
    decisão, liga o chamado na linha do pré-dado e marca a decisão como "confirmado".

    Args:
        pre: store do pré-dado.
        pos: store do pós-dado.
        id_decisao: id da decisão, no formato "DEC-0001".
        confirmar: True para abrir o chamado; False para rejeitar.
        quem: nome do operador; vira "operador:<nome>".
        nota: nota livre do operador, ou None.

    Returns:
        A decisão com `quem`, `nota_operador`, `resultado` e, ao confirmar, `chamado_id`.

    Raises:
        ErroOperacao: a decisão não existe, já foi resolvida, ou (ao confirmar) a ocorrência
            não existe mais.
    """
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
    """Faz o reparo SIMULADO: tira do gabarito os problemas em volta do chamado e devolve quantos tirou.

    Projeta o chamado na rota e remove os problemas cuja distância ao longo da rota é no máximo
    max(30 m, `raio_m` + extensão do problema).

    Args:
        mundo: mundo simulado com o gabarito (`mundo.problemas`); é alterado no lugar.
        rota: rota usada para projetar o chamado em metros ao longo do trajeto.
        ch: chamado reparado.
        raio_m: raio da ocorrência, em metros.

    Returns:
        Quantos problemas saíram do gabarito.
    """
    pos_m = rota.projetar(ch.lat, ch.lon)
    antes = len(mundo.problemas)
    mundo.problemas = [p for p in mundo.problemas
                       if abs(p.posicao_m - pos_m) > max(30.0, raio_m + p.extensao_m)]
    return antes - len(mundo.problemas)


async def dar_baixa(pre: PreDadoStore, pos: MemoryPosDadoStore, mundo: Mundo, rota: Rota, id_chamado: str,
                    qualidade: QualidadeReparo, quem: str) -> tuple[Chamado, int]:
    """Registra a baixa da equipe e devolve o chamado e quantos problemas saíram do gabarito.

    "bom" tira o problema do mundo simulado; "malfeito" deixa o problema lá, para a demonstração
    mostrar a reabertura pelos ônibus (cofre: "Estado do código do pós-dado"). Nos dois casos, o
    chamado vira "reparado", ganha o marco "baixa_da_equipe", e a ocorrência do pré-dado vira
    "em_verificacao" com o contador de passagens sem sinal zerado, à espera dos ônibus. Sem
    ocorrência no pré-dado, o reparo usa o raio de 15 m, o padrão de `raio_m` no contrato.

    Args:
        pre: store do pré-dado.
        pos: store do pós-dado.
        mundo: mundo simulado com o gabarito.
        rota: rota da simulação.
        id_chamado: id do chamado, no formato "CH-0001".
        qualidade: "bom" ou "malfeito" (SIMULADO).
        quem: nome da equipe; vira "equipe:<nome>" no marco.

    Returns:
        Tupla (chamado atualizado, problemas removidos do gabarito; 0 em "malfeito").

    Raises:
        ErroOperacao: o chamado não existe ou não está "aberto" nem "reaberto".
    """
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
    """Lê o que os ônibus disseram sobre os chamados reparados e fecha ou reabre cada um.

    Quem decide se o problema sumiu é o pré-dado (cofre: "Tabela ocorrencias", máquina de
    estados). Ocorrência "sumiu" fecha o chamado; "persistente" (o sinal voltou) reabre e soma
    uma reabertura; qualquer outro status deixa o chamado aguardando. Chamados cuja ocorrência
    não existe mais são ignorados. O "5" do texto de espera repete o número de passagens que o
    pré-dado usa (`PoliticaPercepcao.passagens_sumiu`); não é lido de lá.

    Args:
        pre: store do pré-dado.
        pos: store do pós-dado.

    Returns:
        Tupla (ids fechados, ids reabertos, aguardando), em que aguardando mapeia o id do
        chamado ao texto "k/5 passagens sem sinal".
    """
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
    """Refaz no mundo simulado os reparos bons já registrados e devolve quantos problemas saíram do gabarito.

    Chamado no boot (`app/main.py`): o gabarito é lido de novo do disco, e sem isso um redeploy
    traria de volta um buraco que a equipe consertou (cofre: "Registro do João", commit b0b5144).
    Vale para chamados com reparo "bom" e status "reparado" ou "fechado". Usa sempre o raio de
    15 m, sem ler o `raio_m` da ocorrência.

    Args:
        mundo: mundo simulado recém-carregado; é alterado no lugar.
        rota: rota da simulação.
        pos: store do pós-dado com os chamados.

    Returns:
        Total de problemas removidos.
    """
    removidos = 0
    for ch in pos.chamados.values():
        if ch.reparo_qualidade == "bom" and ch.status in ("reparado", "fechado"):
            removidos += _consertar_no_mundo(mundo, rota, ch, 15.0)
    return removidos
