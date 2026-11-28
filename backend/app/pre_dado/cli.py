"""Roda dias simulados no terminal e imprime o que o agente de percepção gravou.

    uv run python -m app.pre_dado.cli            # um dia, com o detector de visão simulado
    uv run python -m app.pre_dado.cli --dias 3   # três dias seguidos sobre o mesmo store

Usa sempre o store em memória e o `DetectorSimulado`: não precisa de banco nem de chave.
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
    """Simula `dias` dias seguidos sobre o mesmo store em memória e imprime cada dia.

    Para cada dia, imprime as ocorrências (id, status, posição aproximada em metros no trajeto,
    score, subtipo, órgão sugerido e motivo), o placar contra o gabarito, quantos sinais e grupos
    o agente descartou e as lombadas que a câmera reconheceu. O normal do trecho é aprendido uma vez e
    vale para todos os dias. O primeiro dia é 28/11/2026, o dia do Builders Day Rio.

    Args:
        dias: quantos dias simular.
        viagens: viagens por dia.
        seed: seed do primeiro dia; o dia n usa `seed + n`.
    """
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
