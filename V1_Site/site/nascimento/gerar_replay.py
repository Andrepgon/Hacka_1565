"""Exporta um dia do pré-dado para a cena "Do solavanco à linha" (index.html).

Roda o pipeline de verdade (simulador -> detector de sinal -> detector de visão -> agente de
percepção) com as mesmas funções do backend e grava tudo o que a cena desenha em `replay.js`.
Nada é inventado aqui: a cena é um replay do que o código decidiu. Mudou o gabarito
(`backend/data/sim/mundo_padrao.json`) ou uma regra do agente, rode de novo e a cena muda.

    cd backend
    uv run python ../V1_Site/site/nascimento/gerar_replay.py
    uv run python ../V1_Site/site/nascimento/gerar_replay.py --seed 3 --viagens 12

O script não lê o `.env`. O mapa da cena usa um mapa base aberto; para usar o MapTiler, crie à mão
`config.local.js` (fora do git) com `window.MAPTILER_KEY = "sua-chave";`.

A tela "Na rua" (`../na-rua/index.html`) também lê este `replay.js`. O dia simulado é sempre
28/11/2026. Opções: --viagens (padrão 12) e --seed (semente do simulador, padrão 1).
"""

import argparse
import asyncio
import dataclasses
import io
import json
import sys
from datetime import date, datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
sys.path.insert(0, str(RAIZ / "backend"))

from app.pre_dado.agente.percepcao import VERSAO_PIPELINE, AgentePercepcao, Politica  # noqa: E402
from app.pre_dado.catalogo import NOME_CURTO, ROTULO_POR_SUBTIPO  # noqa: E402
from app.pre_dado.db.store import MemoryPreDadoStore  # noqa: E402
from app.pre_dado.geo import carregar_rota  # noqa: E402
from app.pre_dado.pipeline import normal_do_mundo, placar  # noqa: E402
from app.pre_dado.sim.mundo import ROTA_PADRAO, carregar_banco, carregar_mundo  # noqa: E402
from app.pre_dado.sim.viagem import simular_dia  # noqa: E402
from app.pre_dado.sinal.detector import Limiares, detectar_eventos, detectar_semaforos  # noqa: E402
from app.pre_dado.visao.detector import DetectorSimulado  # noqa: E402

# Pesos da fórmula do contrato (calcular_score). Conferidos contra o score de cada linha abaixo.
PESOS = {"passagens": 0.35, "veiculos": 0.25, "linhas": 0.15, "visao": 0.25}


def partes_do_score(oc) -> dict:
    """Devolve a parcela de cada termo no score de uma ocorrência, para a cena mostrar a conta.

    Refaz a fórmula do contrato com PESOS: passagens com sinal / passagens totais, ônibus distintos
    (até 5), linhas distintas (até 3) e confiança da visão (None conta 0). Confere a soma, limitada a
    1, contra o score que o backend gravou.

    Args:
        oc: ocorrência do pré-dado (modelo da linha de `ocorrencias`).

    Returns:
        {"passagens", "veiculos", "linhas", "visao"} com cada parcela arredondada a 4 casas.

    Raises:
        SystemExit: a soma difere do score da ocorrência em mais de 0,002 (a fórmula do backend
            mudou e PESOS precisa ser atualizado).
    """
    partes = {
        "passagens": PESOS["passagens"] * (oc.passagens_com_sinal / oc.passagens_total if oc.passagens_total else 0.0),
        "veiculos": PESOS["veiculos"] * min(oc.veiculos_distintos / 5, 1.0),
        "linhas": PESOS["linhas"] * min(oc.linhas_distintas / 3, 1.0),
        "visao": PESOS["visao"] * (oc.confianca_visao or 0.0),
    }
    if abs(min(sum(partes.values()), 1.0) - oc.score) > 0.002:
        raise SystemExit(f"a fórmula do score mudou no backend ({oc.id}); atualize PESOS neste arquivo")
    return {k: round(v, 4) for k, v in partes.items()}


async def main(viagens: int, seed: int) -> None:
    """Simula um dia, roda o agente de percepção e grava em `replay.js` tudo o que a cena desenha.

    Usa o mundo e o banco de imagens padrão, a rota de backend/data/sim/rota.json, um
    MemoryPreDadoStore e o DetectorSimulado. Além do resultado do agente, roda de novo os detectores
    de sinal para guardar todos os eventos brutos e marca em cada um se o agente o manteve. O arquivo
    define `window.REPLAY` com: meta (contagens e versão do pipeline), rota (pontos [lon, lat] a cada
    10 m), gabarito (problemas, semáforos, lombadas), limiares, politica, normal (limites por célula),
    viagens (amostras e quadros de cada uma), imagens, eventos, capturas, ocorrencias (com a regra e
    as parcelas do score), descartados, decisoes, lombadas_aprendidas_m e placar. Imprime um resumo
    e o placar contra o gabarito.

    Args:
        viagens: número de viagens simuladas no dia.
        seed: semente do simulador; a mesma semente dá o mesmo dia simulado.

    Raises:
        SystemExit: a fórmula do score do backend não bate com PESOS (ver partes_do_score).
    """
    mundo, rota, banco = carregar_mundo(), carregar_rota(ROTA_PADRAO), carregar_banco()
    lim, pol = Limiares(), Politica()
    store, detector = MemoryPreDadoStore(), DetectorSimulado(banco)
    dia = date(2026, 11, 28)
    dia_dt = datetime.combine(dia, datetime.min.time())
    semaforos_m = [s.posicao_m for s in mundo.semaforos]
    lombadas_conhecidas_m = [lomb.posicao_m for lomb in mundo.lombadas if lomb.conhecida]

    normal = normal_do_mundo(mundo, rota, banco, lim)
    frota = simular_dia(mundo, rota, banco, dia=dia_dt, viagens=viagens, seed=seed)
    agente = AgentePercepcao(detector=detector, store=store, banco=banco, politica=pol, limiares=lim)
    resumo = await agente.processar_dia(frota, dia=dia, normal=normal,
                                        lombadas_conhecidas_m=lombadas_conhecidas_m, semaforos_m=semaforos_m)
    resultado = placar(mundo, rota, resumo.ocorrencias)

    # Todos os eventos que o detector de sinal levantou, antes de o agente descartar algum.
    indice = {v.id_viagem: i for i, v in enumerate(frota)}
    brutos = []
    for viagem in frota:
        brutos += detectar_eventos(viagem, normal, lombadas_conhecidas_m=lombadas_conhecidas_m,
                                   semaforos_m=semaforos_m, lim=lim)
    brutos += detectar_semaforos(frota, normal, semaforos_m=semaforos_m, dia=dia_dt, lim=lim)
    eventos = []
    for ev in brutos:
        eventos.append({
            "id": ev.id_evento, "viagem": indice.get(ev.id_viagem, -1), "veiculo": ev.id_veiculo,
            "tipo": ev.evento_tipo, "m": ev.posicao_m, "valor": ev.intensidade_valor, "kmh": ev.velocidade_kmh,
            "lat": ev.latitude, "lon": ev.longitude,
            "t": (ev.evento_datahora - frota[indice[ev.id_viagem]].inicio).total_seconds() if ev.id_viagem in indice else None,
            "mantido": await store.obter_evento(ev.id_evento) is not None,
        })

    capturas, quadros_total = [], 0
    for i, viagem in enumerate(frota):
        for q in viagem.quadros:
            quadros_total += 1
            cap = await store.obter_captura(f"CAP-{q.id_quadro}")
            if cap:
                capturas.append({
                    "id": cap.id_captura, "viagem": i, "t": q.t, "m": q.posicao_m, "lat": q.latitude,
                    "lon": q.longitude, "motivo": cap.motivo_analise, "imagem": q.imagem,
                    "rotulo_imagem": banco.rotulo_de(q.imagem),
                    "deteccoes": [{"rotulo": d.rotulo, "nome": NOME_CURTO.get(d.rotulo, d.rotulo),
                                   "confianca": d.confianca_proporcao} for d in cap.deteccoes],
                })

    ocorrencias = []
    for oc in resumo.ocorrencias:
        linha = json.loads(oc.model_dump_json())
        rotulo = ROTULO_POR_SUBTIPO[oc.subtipo_id]
        ocorrencias.append({
            "linha": linha, "m": rota.projetar(oc.lat, oc.lon), "rotulo": rotulo, "nome": NOME_CURTO[rotulo],
            "regra": oc.motivo.rsplit("Regra: ", 1)[-1].rstrip("."), "score_partes": partes_do_score(oc),
        })

    fim = min(mundo.extensao_m, rota.comprimento_m)
    celulas = int(fim // lim.celula_m) + 1
    imagens = sorted({q.imagem for v in frota for q in v.quadros})
    replay = {
        "meta": {
            "gerado_em": datetime.now().isoformat(timespec="seconds"), "versao_pipeline": VERSAO_PIPELINE,
            "detector_visao": resumo.detector_visao, "dia": dia.isoformat(), "linha": rota.linha,
            "nome_linha": rota.nome, "seed": seed, "viagens": len(frota), "extensao_m": fim,
            "amostras_total": sum(len(v.amostras) for v in frota), "quadros_total": quadros_total,
            "quadros_analisados": resumo.quadros_analisados, "eventos_brutos": len(brutos),
            "eventos_mantidos": resumo.eventos_sinal, "pesos_score": PESOS,
        },
        "rota": [[round(lo, 6), round(la, 6)] for la, lo in (rota.ponto(m) for m in range(0, int(fim) + 1, 10))],
        "gabarito": {
            "problemas": [{"id": p.id, "rotulo": p.rotulo, "nome": NOME_CURTO.get(p.rotulo, p.rotulo),
                           "m": p.posicao_m, "extensao_m": p.extensao_m, "severidade": p.severidade,
                           "lat": rota.ponto(p.posicao_m)[0], "lon": rota.ponto(p.posicao_m)[1]}
                          for p in mundo.problemas],
            "semaforos": [{"m": s.posicao_m, "apagado": s.apagado, "lat": rota.ponto(s.posicao_m)[0],
                           "lon": rota.ponto(s.posicao_m)[1]} for s in mundo.semaforos],
            "lombadas": [{"m": lomb.posicao_m, "conhecida": lomb.conhecida, "lat": rota.ponto(lomb.posicao_m)[0],
                          "lon": rota.ponto(lomb.posicao_m)[1]} for lomb in mundo.lombadas],
        },
        "limiares": dataclasses.asdict(lim),
        "politica": dataclasses.asdict(pol),
        "normal": {
            "celula_m": lim.celula_m,
            # Limite que um pico vertical precisa passar em cada célula (a mesma conta do detector).
            "limite_vertical_g": [round(max(lim.impacto_min_g, lim.fator_sobre_normal * normal.vertical_p95.get(c, 0.0)), 3)
                                  for c in range(celulas)],
            "limite_lateral_g": [round(max(lim.desvio_min_g, lim.fator_sobre_normal * normal.lateral_p95.get(c, 0.0)), 3)
                                 for c in range(celulas)],
            "vertical_p95_g": [round(normal.vertical_p95.get(c, 0.0), 3) for c in range(celulas)],
            "velocidade_p50_kmh": [round(normal.velocidade_p50.get(c, 0.0), 1) for c in range(celulas)],
        },
        "viagens": [{
            "id": v.id_viagem, "veiculo": v.id_veiculo, "inicio": v.inicio.isoformat(timespec="minutes"),
            "t": [a.t for a in v.amostras], "m": [a.posicao_m for a in v.amostras],
            "lat": [round(a.latitude, 6) for a in v.amostras], "lon": [round(a.longitude, 6) for a in v.amostras],
            "kmh": [a.velocidade_kmh for a in v.amostras], "pv": [a.pico_vertical_g for a in v.amostras],
            "pl": [a.pico_lateral_g for a in v.amostras],
            # Todos os quadros da câmera (1 a cada 20 m): instante, posição e qual imagem do banco.
            "q_t": [q.t for q in v.quadros], "q_m": [q.posicao_m for q in v.quadros],
            "q_img": [imagens.index(q.imagem) for q in v.quadros],
        } for v in frota],
        "imagens": imagens,
        "eventos": eventos,
        "capturas": capturas,
        "ocorrencias": ocorrencias,
        "descartados": resumo.descartados,
        "decisoes": [d.model_dump() for d in resumo.decisoes],
        "lombadas_aprendidas_m": resumo.lombadas_aprendidas_m,
        "placar": resultado.model_dump(),
    }
    (AQUI / "replay.js").write_text(
        "// Gerado por gerar_replay.py a partir do pipeline do pré-dado. Não edite à mão.\n"
        "window.REPLAY = " + json.dumps(replay, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    print(f"replay.js: {len(frota)} viagens, {replay['meta']['amostras_total']} amostras, {len(brutos)} eventos de sinal "
          f"({resumo.eventos_sinal} mantidos), {len(capturas)} de {quadros_total} quadros analisados, "
          f"{len(ocorrencias)} ocorrências, {len(resumo.descartados)} descartados")
    print(f"placar: {len(resultado.encontrados)}/{resultado.problemas_no_gabarito} encontrados, "
          f"{len(resultado.perdidos)} perdidos, {len(resultado.alarmes_falsos)} alarme(s) falso(s)")


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--viagens", type=int, default=12)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    asyncio.run(main(args.viagens, args.seed))
