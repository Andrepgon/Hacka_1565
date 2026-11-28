"""Run simulated days in the terminal and print what the perception agent wrote.

    uv run python -m app.pre_dado.cli            # one day, simulated vision detector
    uv run python -m app.pre_dado.cli --dias 3   # three days on the same store
"""

import argparse
import asyncio
import io
import sys
from datetime import date, timedelta

from app.pre_dado.db.store import MemoryPreDadoStore
from app.pre_dado.geo import carregar_rota
from app.pre_dado.pipeline import normal_do_mundo, rodar_dia
from app.pre_dado.sim.mundo import ROTA_PADRAO, carregar_banco, carregar_mundo
from app.pre_dado.visao.detector import DetectorSimulado


async def main(dias: int, viagens: int, seed: int) -> None:
    mundo, rota, banco = carregar_mundo(), carregar_rota(ROTA_PADRAO), carregar_banco()
    store, detector = MemoryPreDadoStore(), DetectorSimulado(banco)
    normal = normal_do_mundo(mundo, rota, banco)
    for n in range(dias):
        dia = date(2026, 11, 28) + timedelta(days=n)
        resumo, placar = await rodar_dia(mundo=mundo, rota=rota, banco=banco, detector=detector, store=store,
                                         dia=dia, viagens=viagens, seed=seed + n, normal=normal)
        print(f"\n=== {dia} | {resumo.viagens} viagens | {resumo.eventos_sinal} eventos de sinal | "
              f"{resumo.quadros_analisados} quadros ({resumo.detector_visao}) ===")
        for oc in resumo.ocorrencias:
            print(f"{oc.id} [{oc.status}] m~{rota.projetar(oc.lat, oc.lon):.0f} score {oc.score:.2f} | {oc.subtipo[:34]} -> {oc.orgao_sugerido}\n    {oc.motivo}")
        print(f"placar: {len(placar.encontrados)}/{placar.problemas_no_gabarito} encontrados | "
              f"perdidos: {[p['rotulo'] for p in placar.perdidos]} | "
              f"alarmes falsos: {[a['subtipo'] for a in placar.alarmes_falsos]}")
        print(f"descartados: {len(resumo.descartados)} | lombadas aprendidas (m): {resumo.lombadas_aprendidas_m}")


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--dias", type=int, default=1)
    parser.add_argument("--viagens", type=int, default=12)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    asyncio.run(main(args.dias, args.viagens, args.seed))
