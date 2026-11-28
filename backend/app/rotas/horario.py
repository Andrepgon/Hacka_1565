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
                "horario_motivo": motivo, "ruidoso": j.ruidoso}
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
            "horario_motivo": motivo, "ruidoso": j.ruidoso}
