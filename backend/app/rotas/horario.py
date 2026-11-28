"""Quando ir: o melhor horário do turno da equipe para cada parada, a agenda e a capacidade do turno. REGRA, sem LLM.

Entradas:
- `data/janelas_servico.csv`: por serviço, se é urgente (vai no começo do turno), se faz barulho (só a partir
  das 8h), as horas em que pode ser feito e a duração estimada. São REGRAS DO TIME, a confirmar com cada órgão e
  com a lei municipal de ruído (FONTE_JANELAS); a página avisa. A duração do tapa-buraco tem referência pública
  (coluna `fonte_duracao`); as outras são estimativa do time.
- Viagens de ônibus por hora no trecho, em `data/gtfs_impacto.json`, tiradas do GTFS (dados de horário do
  transporte) real da SMTR (Secretaria Municipal de Transportes). Servem de indicador de trânsito: a equipe vai
  na hora com menos ônibus passando.

Turno: 7h às 16h (SIMULADO). Deslocamento entre paradas: linha reta x 1,3 a VELOCIDADE_KMH, mais PREPARO_MIN.
A urgência do serviço é lida do texto de `horario_motivo` começar com "Urgente" (escrito por `melhor_horario`).
"""

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.pos_dado.ferramentas import DIST_MAX_TRECHO_M, _trechos_gtfs
from app.pre_dado.geo import haversine_m

TURNO_INICIO, TURNO_FIM = 7, 16
JANELAS_CSV = Path(__file__).resolve().parents[2] / "data" / "janelas_servico.csv"
FONTE_JANELAS = "regra do time, a confirmar com o órgão e com a lei municipal de ruído"


@dataclass(frozen=True)
class Janela:
    """Uma linha de janelas_servico.csv: quando e quanto tempo um serviço pode ser feito.

    Attributes:
        rotulo: Rótulo do subtipo (o mesmo de `Protocolo.rotulo`).
        urgente: Vai no começo do turno, qualquer que seja o trânsito.
        ruidoso: Faz barulho: só a partir das 8h.
        hora_inicio: Primeira hora permitida (0-23).
        hora_fim: Hora em que a janela fecha (exclusiva).
        duracao_min: Duração estimada do serviço, em minutos.
        observacao: Texto acrescentado ao motivo do horário; pode ser vazio.
    """

    rotulo: str
    urgente: bool
    ruidoso: bool
    hora_inicio: int
    hora_fim: int
    duracao_min: int
    observacao: str


@lru_cache
def janelas() -> dict[str, Janela]:
    """Lê janelas_servico.csv uma vez (cache) e devolve a janela de cada serviço por rótulo."""
    with JANELAS_CSV.open(encoding="utf-8", newline="") as fh:
        return {r["rotulo"]: Janela(r["rotulo"], r["urgente"] == "sim", r["ruidoso"] == "sim", int(r["hora_inicio"]),
                                    int(r["hora_fim"]), int(r["duracao_min"]), r["observacao"])
                for r in csv.DictReader(fh)}


def onibus_por_hora(lat: float, lon: float) -> list[int] | None:
    """Devolve as viagens de ônibus por hora do trecho GTFS mais próximo do ponto.

    Só considera trechos até DIST_MAX_TRECHO_M (o mesmo raio de `pos_dado.ferramentas.viagens_no_ponto`) que
    tenham `viagens_por_hora`.

    Args:
        lat: Latitude, em graus.
        lon: Longitude, em graus.

    Returns:
        Lista de 24 números, o índice é a hora do dia; None se nenhum trecho com esse dado estiver perto.
    """
    melhor, dist = None, DIST_MAX_TRECHO_M
    for t in _trechos_gtfs():
        d = haversine_m(lat, lon, t["lat"], t["lon"])
        if d <= dist and t.get("viagens_por_hora"):
            melhor, dist = t, d
    return melhor["viagens_por_hora"] if melhor else None


def melhor_horario(rotulo: str | None, lat: float, lon: float) -> dict:
    """Escolhe a melhor hora do turno para um serviço num ponto e explica a escolha.

    Serviço urgente: 7h, qualquer que seja o trânsito. Os outros: dentro da janela do serviço cortada pelo turno
    (7h às 16h), a hora com menos ônibus no trecho (empate: a mais cedo); sem dado de ônibus, a primeira hora
    permitida. Serviço fora de janelas_servico.csv usa janela de 7h às 16h, sem urgência nem barulho, com 60 min.

    Args:
        rotulo: Rótulo do subtipo (`Protocolo.rotulo`), ou None sem protocolo.
        lat: Latitude da parada, em graus.
        lon: Longitude da parada, em graus.

    Returns:
        Dicionário com `melhor_horario` (ex.: "10h–11h"), `onibus_hora` (ônibus/h nessa hora, ou None),
        `horario_motivo` (frase em português; começa com "Urgente" só para serviço urgente), `ruidoso` e
        `duracao_min`.
    """
    j = janelas().get(rotulo or "")
    if j is None:
        j = Janela(rotulo or "", False, False, TURNO_INICIO, TURNO_FIM, 60, "")
    por_hora = onibus_por_hora(lat, lon)
    if j.urgente:
        h = TURNO_INICIO
        motivo = "Urgente: vai no começo do turno, qualquer que seja o trânsito."
        if j.observacao:
            motivo += " " + j.observacao
        return {"melhor_horario": f"{h}h–{h + 1}h", "onibus_hora": por_hora[h] if por_hora else None,
                "horario_motivo": motivo, "ruidoso": j.ruidoso, "duracao_min": j.duracao_min}
    ini, fim = max(TURNO_INICIO, j.hora_inicio), min(TURNO_FIM, j.hora_fim)
    horas = list(range(ini, max(ini + 1, fim)))
    if not por_hora:
        h = horas[0]
        motivo = "Sem dado de ônibus no trecho: primeira hora permitida."
    else:
        h = min(horas, key=lambda x: (por_hora[x], x))
        pico = max(range(TURNO_INICIO, TURNO_FIM), key=lambda x: por_hora[x])
        if por_hora[pico] > por_hora[h]:
            motivo = (f"Menos trânsito: {por_hora[h]} ônibus/h às {h}h, contra {por_hora[pico]}/h às {pico}h "
                      "(pico do trecho no turno).")
        else:
            motivo = f"Trânsito parecido o turno todo ({por_hora[h]} ônibus/h): primeira hora permitida."
    if j.ruidoso:
        motivo += " Serviço com barulho: só a partir das 8h."
    return {"melhor_horario": f"{h}h–{h + 1}h", "onibus_hora": por_hora[h] if por_hora else None,
            "horario_motivo": motivo, "ruidoso": j.ruidoso, "duracao_min": j.duracao_min}


VELOCIDADE_KMH = 25.0  # caminhão da equipe na cidade (simulado), para o deslocamento entre paradas
PREPARO_MIN = 10  # estacionar e sinalizar a área (os 10 min de preparo de docs/contrato-rotas.md)


def _hhmm(minutos: float) -> str:
    """Formata minutos desde a meia-noite como hora do relógio (560 -> "9h20"), arredondando o minuto."""
    m = int(round(minutos))
    return f"{m // 60}h{m % 60:02d}"


def agendar(paradas: list[dict], base: dict) -> None:
    """Escreve a agenda de cada parada, na ordem da visita, alterando as paradas no lugar.

    Uma parada por vez: começa depois do fim da anterior mais o deslocamento (linha reta x 1,3 a
    VELOCIDADE_KMH, mais PREPARO_MIN), a primeira saindo da base às 7h. Serviço com barulho não começa antes das
    8h. Uma parada espera pela sua melhor hora só se essa hora ainda estiver à frente e o serviço terminar até
    as 16h; se a hora de início cair em outra hora, `melhor_horario` e `horario_motivo` passam a dizer a hora
    real. Só o serviço urgente pela janela (`horario_motivo` começa com "Urgente") é tratado como urgente
    aqui: sai sem esperar e pode começar às 7h mesmo com barulho. Paradas com prazo estourado ou reabertas
    seguem a regra dos outros serviços.

    Args:
        paradas: Paradas na ordem da visita, com `lat`, `lon`, `melhor_horario`, `horario_motivo`, `ruidoso`
            e `duracao_min` (sem duração, vale 60 min).
        base: Ponto de saída, com `lat` e `lon`.

    Returns:
        None. Cada parada ganha `chegada` e `saida` (ex.: "9h20") e `fora_do_turno` (True se termina depois
        das 16h).
    """
    from app.pre_dado.geo import haversine_m as dist

    t = TURNO_INICIO * 60.0
    lat, lon = base["lat"], base["lon"]
    for p in paradas:
        t += dist(lat, lon, p["lat"], p["lon"]) * 1.3 / 1000 / VELOCIDADE_KMH * 60 + PREPARO_MIN
        lat, lon = p["lat"], p["lon"]
        urg = (p.get("horario_motivo") or "").startswith("Urgente")
        cedo = 8 * 60 if p.get("ruidoso") and not urg else TURNO_INICIO * 60
        ideal = int((p.get("melhor_horario") or "7h").split("h")[0]) * 60
        inicio = max(t, cedo)
        dur = p.get("duracao_min") or 60
        if not urg and ideal > inicio and ideal + dur <= TURNO_FIM * 60:
            inicio = ideal
        elif not urg and int(inicio // 60) != ideal // 60:
            por_hora = onibus_por_hora(p["lat"], p["lon"])
            h = int(inicio // 60)
            n = por_hora[h] if por_hora and h < 24 else None
            p["horario_motivo"] = (f"A melhor hora seria {ideal // 60}h, mas a equipe ainda está na parada anterior: "
                                   f"chega às {_hhmm(inicio)}" + (f" ({n} ônibus/h no trecho)." if n is not None else "."))
            p["melhor_horario"] = f"{h}h–{h + 1}h"
        p["chegada"], p["saida"] = _hhmm(inicio), _hhmm(inicio + dur)
        p["fora_do_turno"] = inicio + dur > TURNO_FIM * 60
        t = inicio + dur


def _deslocamento_min(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Devolve os minutos de um ponto a outro: linha reta x 1,3 a VELOCIDADE_KMH, mais PREPARO_MIN."""
    return haversine_m(lat1, lon1, lat2, lon2) * 1.3 / 1000 / VELOCIDADE_KMH * 60 + PREPARO_MIN


def caber_no_turno(candidatas: list[dict], base: dict) -> tuple[list[dict], list[tuple[dict, str]]]:
    """REGRA: a capacidade do dia é TEMPO, não um número fixo de paradas.

    Percorre as paradas na ordem recebida e mantém cada uma cujo serviço (deslocamento, preparo e duração; com
    barulho só a partir das 8h) ainda termina até as 16h. Ao contrário de `agendar`, não espera pela melhor hora. As
    urgentes ficam sempre, mesmo passando das 16h; aqui contam como urgentes o serviço urgente pela janela, o
    prazo estourado e a parada reaberta. Uma parada que não coube não ocupa tempo do turno.

    Args:
        candidatas: Paradas em ordem de prioridade.
        base: Ponto de saída, com `lat` e `lon`.

    Returns:
        Tupla `(mantidas, deixadas)`: `mantidas` na ordem recebida; `deixadas` como `[(parada, "17h10")]`, com a
        hora em que o serviço terminaria.
    """
    t, lat, lon = TURNO_INICIO * 60.0, base["lat"], base["lon"]
    dentro, fora = [], []
    for p in candidatas:
        urg = (p.get("horario_motivo") or "").startswith("Urgente") or p.get("prazo_estourado") or p.get("reaberto")
        inicio = t + _deslocamento_min(lat, lon, p["lat"], p["lon"])
        if p.get("ruidoso") and not (p.get("horario_motivo") or "").startswith("Urgente"):
            inicio = max(inicio, 8 * 60)
        fim = inicio + (p.get("duracao_min") or 60)
        if fim <= TURNO_FIM * 60 or urg:
            dentro.append(p)
            t, lat, lon = fim, p["lat"], p["lon"]
        else:
            fora.append((p, _hhmm(fim)))
    return dentro, fora


def cortar_turno(paradas: list[dict], base: dict) -> list[tuple[dict, str]]:
    """REGRA, depois da ordem final: parada não urgente que termina depois das 16h sai da rota e a agenda é refeita.

    Repete `agendar` e tira, a cada volta, a última parada fora do turno que não seja urgente (serviço urgente
    pela janela, prazo estourado ou reaberta), até nenhuma sobrar. Altera `paradas` no lugar e renumera `ordem`
    a partir de 1.

    Args:
        paradas: Paradas na ordem final.
        base: Ponto de saída, com `lat` e `lon`.

    Returns:
        Lista `[(parada_removida, "16h40")]`, com a hora de saída agendada no momento do corte, na ordem em que
        foram removidas; vazia se tudo coube.
    """
    removidas = []
    while True:
        agendar(paradas, base)
        fora = next((p for p in reversed(paradas) if p.get("fora_do_turno")
                     and not (p.get("horario_motivo") or "").startswith("Urgente")
                     and not p.get("prazo_estourado") and not p.get("reaberto")), None)
        if fora is None:
            break
        removidas.append((fora, fora["saida"]))
        paradas.remove(fora)
    for i, p in enumerate(paradas, start=1):
        p["ordem"] = i
    return removidas
