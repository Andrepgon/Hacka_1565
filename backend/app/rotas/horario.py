"""When to go: the best hour of the crew's shift for each stop. RULE, not LLM.

Inputs:
- `data/janelas_servico.csv`: per service, whether it is urgent (goes at the start of the shift), whether it is
  noisy (only from 8h) and the hours it may be done. These are the TEAM'S RULES, to be confirmed with each agency
  and the municipal noise law: the page says so.
- Bus trips per hour on the stretch (real SMTR GTFS, `data/gtfs_impacto.json`), used as a proxy for traffic:
  the crew goes in the hour with the fewest buses passing.

Shift: 7h to 16h (SIMULATED).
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
    rotulo: str
    urgente: bool
    ruidoso: bool
    hora_inicio: int
    hora_fim: int
    duracao_min: int
    observacao: str


@lru_cache
def janelas() -> dict[str, Janela]:
    with JANELAS_CSV.open(encoding="utf-8", newline="") as fh:
        return {r["rotulo"]: Janela(r["rotulo"], r["urgente"] == "sim", r["ruidoso"] == "sim", int(r["hora_inicio"]),
                                    int(r["hora_fim"]), int(r["duracao_min"]), r["observacao"])
                for r in csv.DictReader(fh)}


def onibus_por_hora(lat: float, lon: float) -> list[int] | None:
    melhor, dist = None, DIST_MAX_TRECHO_M
    for t in _trechos_gtfs():
        d = haversine_m(lat, lon, t["lat"], t["lon"])
        if d <= dist and t.get("viagens_por_hora"):
            melhor, dist = t, d
    return melhor["viagens_por_hora"] if melhor else None


def melhor_horario(rotulo: str | None, lat: float, lon: float) -> dict:
    """{'melhor_horario': '10h–11h', 'onibus_hora': 37, 'horario_motivo': '...'}"""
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


VELOCIDADE_KMH = 25.0  # crew truck in the city (simulated), for the gap between stops
PREPARO_MIN = 10  # park, signal the area


def _hhmm(minutos: float) -> str:
    m = int(round(minutos))
    return f"{m // 60}h{m % 60:02d}"


def agendar(paradas: list[dict], base: dict) -> None:
    """Sets `chegada`/`saida` (e.g. "9h20") on each stop, in visiting order: one stop at a time, each starting
    after the previous one ends plus the drive; a stop waits for its best hour only if that hour is still ahead
    and the wait fits the shift. Updates `melhor_horario`/`horario_motivo` when the plan moves a stop."""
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
            inicio = ideal  # worth waiting for the quieter hour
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
    return haversine_m(lat1, lon1, lat2, lon2) * 1.3 / 1000 / VELOCIDADE_KMH * 60 + PREPARO_MIN


def caber_no_turno(candidatas: list[dict], base: dict) -> tuple[list[dict], list[tuple[dict, str]]]:
    """RULE: the day's capacity is TIME, not a fixed number of stops. Walks the stops in priority order and keeps
    each one whose service (duration + drive + setup, noisy only from 8h) still ends by 16h. Urgent stops always
    stay (flagged `fora_do_turno` if they overflow). Returns (kept, [(left_out, 'would end at 17h10')])."""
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
    """RULE, after the final order: a non-urgent stop that ends after 16h leaves the route (postponed), and the
    clock is recomputed. Changes `paradas` in place; returns [(removed, 'would end at 16h40')]."""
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
