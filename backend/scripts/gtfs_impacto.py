"""Bus trips per weekday along the demo route, from the SMTR GTFS (real data).

For every sample point of the route (each PASSO_M meters), counts the weekday trips of every
GTFS shape that passes within RAIO_M, and the lines (route_short_name) behind them.
Frequency-based trips count one departure per headway between start and end.

    uv run python scripts/gtfs_impacto.py <gtfs_schedule.zip>
writes data/gtfs_impacto.json (read by app.pos_dado.ferramentas.impacto_onibus).
"""

import csv
import io
import json
import math
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.pre_dado.geo import carregar_rota  # noqa: E402
from app.pre_dado.sim.mundo import ROTA_PADRAO  # noqa: E402

PASSO_M, RAIO_M, SERVICO = 50.0, 25.0, "U_REG"  # U_REG = weekdays in calendar.txt
SAIDA = Path(__file__).resolve().parents[1] / "data" / "gtfs_impacto.json"


def segundos(hhmmss: str) -> int:
    h, m, s = (int(x) for x in hhmmss.split(":"))
    return h * 3600 + m * 60 + s


def ler(z: zipfile.ZipFile, nome: str):
    return csv.DictReader(io.TextIOWrapper(z.open(nome), encoding="utf-8-sig"))


def dist_ponto_segmento_m(lat, lon, a, b) -> float:
    k = 111_320.0
    cx = math.cos(math.radians(lat))
    px, py = 0.0, 0.0
    ax, ay = (a[1] - lon) * k * cx, (a[0] - lat) * k
    bx, by = (b[1] - lon) * k * cx, (b[0] - lat) * k
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(ax + t * dx - px, ay + t * dy - py)


def main(gtfs: str) -> None:
    rota = carregar_rota(ROTA_PADRAO)
    amostras = [rota.ponto(i * PASSO_M) for i in range(int(rota.comprimento_m // PASSO_M) + 1)]
    lats, lons = [a[0] for a in amostras], [a[1] for a in amostras]
    margem = 0.003
    caixa = (min(lats) - margem, max(lats) + margem, min(lons) - margem, max(lons) + margem)

    with zipfile.ZipFile(gtfs) as z:
        linha_da_rota = {r["route_id"]: r["route_short_name"] for r in ler(z, "routes.txt")}
        viagens_freq: dict[str, int] = defaultdict(int)
        hora_freq: dict[str, list[int]] = defaultdict(lambda: [0] * 24)
        for f in ler(z, "frequencies.txt"):
            ini, fim, passo = segundos(f["start_time"]), segundos(f["end_time"]), max(1, int(f["headway_secs"]))
            viagens_freq[f["trip_id"]] += max(1, (fim - ini) // passo)
            for t in range(ini, max(ini + 1, fim), passo):  # departure hour (approximation: no travel offset)
                hora_freq[f["trip_id"]][(t // 3600) % 24] += 1
        por_shape: dict[str, int] = defaultdict(int)
        hora_shape: dict[str, list[int]] = defaultdict(lambda: [0] * 24)
        linhas_shape: dict[str, set] = defaultdict(set)
        for t in ler(z, "trips.txt"):
            if t["service_id"] != SERVICO or not t["shape_id"]:
                continue
            por_shape[t["shape_id"]] += viagens_freq.get(t["trip_id"], 1)
            if t["trip_id"] in hora_freq:
                hora_shape[t["shape_id"]] = [a + b for a, b in zip(hora_shape[t["shape_id"]], hora_freq[t["trip_id"]])]
            linhas_shape[t["shape_id"]].add(linha_da_rota.get(t["route_id"], t["route_id"]))
        pontos: dict[str, list] = defaultdict(list)
        for s in ler(z, "shapes.txt"):
            if s["shape_id"] in por_shape:
                pontos[s["shape_id"]].append((int(s["shape_pt_sequence"]), float(s["shape_pt_lat"]),
                                              float(s["shape_pt_lon"])))

    perto: dict[str, list] = {}
    for sid, pts in pontos.items():
        pts.sort()
        coords = [(la, lo) for _, la, lo in pts]
        if any(caixa[0] <= la <= caixa[1] and caixa[2] <= lo <= caixa[3] for la, lo in coords):
            perto[sid] = coords

    trechos = []
    for i, (la, lo) in enumerate(amostras):
        shapes = [sid for sid, cs in perto.items()
                  if any(dist_ponto_segmento_m(la, lo, cs[j], cs[j + 1]) <= RAIO_M for j in range(len(cs) - 1))]
        linhas = sorted({ln for sid in shapes for ln in linhas_shape[sid]})
        trechos.append({"posicao_m": i * PASSO_M, "lat": round(la, 6), "lon": round(lo, 6),
                        "viagens_dia_util": sum(por_shape[s] for s in shapes), "linhas": linhas,
                        "viagens_por_hora": [sum(hora_shape[s][h] for s in shapes) for h in range(24)]})

    SAIDA.write_text(json.dumps({
        "fonte": "GTFS SMTR, Prefeitura do Rio de Janeiro (gtfs_schedule.zip do desafio Builders Day)",
        "servico": "dia útil (U_REG)", "passo_m": PASSO_M, "raio_m": RAIO_M,
        "viagens_por_hora": "partidas por hora das viagens por frequência (sem o tempo até o trecho: aproximação)",
        "linha_base": rota.linha, "trechos": trechos,
    }, ensure_ascii=False, indent=0), encoding="utf-8")
    mx = max(trechos, key=lambda t: t["viagens_dia_util"])
    print(f"{len(trechos)} trechos; máximo {mx['viagens_dia_util']} viagens/dia ({len(mx['linhas'])} linhas)")


if __name__ == "__main__":
    main(sys.argv[1])
