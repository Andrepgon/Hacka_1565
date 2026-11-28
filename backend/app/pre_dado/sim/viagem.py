"""Simulated bus trips over the world: speed, accelerometer peaks and camera frames.

One sample per second, as an on-board unit would report: position, speed and the peak
vertical and lateral acceleration within that second. Deterministic for a given seed.
"""

import random
from datetime import datetime, timedelta

from app.pre_dado.geo import Rota
from app.pre_dado.models import Amostra, Quadro, Viagem
from app.pre_dado.sim.mundo import DESVIAVEL, OBSTACULO, VERTICAL, ZONA_LENTA, BancoImagens, Mundo

ESPACO_QUADROS_M = 20.0  # one frame every 20 m
ERRO_GPS_M = 3.0
CHANCE_DE_PEGAR_BURACO = 0.25  # a driver who sees a pothole swerves; one in four fails to dodge it


def simular_viagem(
    mundo: Mundo,
    rota: Rota,
    banco: BancoImagens,
    *,
    id_veiculo: str,
    id_linha: str,
    inicio: datetime,
    seed: int,
) -> Viagem:
    rng = random.Random(seed)
    fim = min(mundo.extensao_m, rota.comprimento_m)
    cruzeiro = rng.uniform(28, 38) / 3.6  # m/s; each driver has a pace
    # Red lights this trip hits (seconds still to wait) and the vertical problems the wheel goes over.
    # A pothole is seen and dodged most of the time; a manhole cover or a badly closed trench is not.
    espera = {i: rng.uniform(8, 40) for i, s in enumerate(mundo.semaforos) if not s.apagado and rng.random() < 0.55}
    acerta = {
        p.id: rng.random() < (CHANCE_DE_PEGAR_BURACO if p.rotulo in DESVIAVEL else 0.5 + 0.45 * p.severidade)
        for p in mundo.problemas if p.rotulo in VERTICAL
    }

    id_viagem = f"{id_veiculo}-{inicio:%Y%m%d%H%M}"
    s, v, t = 0.0, 0.0, 0.0
    amostras: list[Amostra] = []
    quadros: list[Quadro] = []
    while s < fim and t < 3 * 3600:
        alvo = cruzeiro * rng.uniform(0.9, 1.1)
        parado_em: int | None = None
        for p in mundo.problemas:
            if p.rotulo in ZONA_LENTA and p.posicao_m - 15 <= s <= p.posicao_m + p.extensao_m:
                alvo = min(alvo, rng.uniform(5, 9) / 3.6)
            elif p.rotulo in OBSTACULO and p.posicao_m - 30 <= s <= p.posicao_m + 8:
                alvo = min(alvo, rng.uniform(9, 13) / 3.6)
        for lomb in mundo.lombadas:
            if lomb.posicao_m - 30 <= s <= lomb.posicao_m + 4:
                alvo = min(alvo, rng.uniform(8, 12) / 3.6)
        for i, sem in enumerate(mundo.semaforos):
            dist = sem.posicao_m - s
            if sem.apagado and -5 <= dist <= 25:
                alvo = min(alvo, 18 / 3.6)  # dark traffic light: crosses carefully, never waits
            elif espera.get(i, 0) > 0 and 0 <= dist <= 35:
                if dist <= 6:
                    alvo, parado_em = 0.0, i
                else:
                    alvo = min(alvo, max(1.0, dist / 5))

        v = min(alvo, v + 1.0) if alvo > v else max(alvo, v - 2.2)
        if parado_em is not None and v < 0.3:
            espera[parado_em] -= 1.0
        s_novo = s + v
        kmh = v * 3.6

        pico_v = abs(rng.gauss(0, 0.06)) + 0.03
        pico_l = abs(rng.gauss(0, 0.04))
        for p in mundo.problemas:
            if not (s < p.posicao_m <= s_novo):
                continue
            if p.rotulo in VERTICAL:
                if acerta[p.id]:
                    pico_v = max(pico_v, (0.55 + 0.9 * p.severidade) * min(1.0, kmh / 25) + rng.gauss(0, 0.07))
                elif p.rotulo in DESVIAVEL:
                    # Swerved around it: the lateral axis feels the manoeuvre (wider for a bigger hole).
                    pico_l = max(pico_l, 0.36 + 0.2 * p.severidade + rng.gauss(0, 0.04))
                else:
                    pico_l = max(pico_l, rng.uniform(0.15, 0.3))  # the wheel missed it by chance
            elif p.rotulo in OBSTACULO:
                pico_l = max(pico_l, 0.4 + 0.3 * p.severidade + rng.gauss(0, 0.04))
        for lomb in mundo.lombadas:
            if s < lomb.posicao_m <= s_novo:
                pico_v = max(pico_v, 0.45 * min(1.6, kmh / 10) + rng.gauss(0, 0.05))
        if rng.random() < 0.0015:  # loose cargo, door slam, sensor glitch
            pico_v = max(pico_v, rng.uniform(0.5, 1.1))

        t += 1.0
        posicao = min(max(s_novo + rng.gauss(0, ERRO_GPS_M), 0.0), fim)
        lat, lon = rota.ponto(posicao)
        amostras.append(
            Amostra(
                t=t, posicao_m=round(posicao, 1), latitude=lat, longitude=lon, velocidade_kmh=round(kmh, 1),
                pico_vertical_g=round(max(pico_v, 0.0), 3), pico_lateral_g=round(max(pico_l, 0.0), 3),
            )
        )
        if int(s_novo // ESPACO_QUADROS_M) > int(s // ESPACO_QUADROS_M):
            quadros.append(
                Quadro(
                    id_quadro=f"{id_viagem}-Q{len(quadros):04d}", t=t, posicao_m=round(posicao, 1),
                    latitude=lat, longitude=lon, velocidade_kmh=round(kmh, 1),
                    imagem=banco.escolher(_o_que_a_camera_ve(mundo, s_novo), rng),
                )
            )
        s = s_novo
    return Viagem(id_viagem=id_viagem, id_veiculo=id_veiculo, id_linha=id_linha, inicio=inicio,
                  amostras=amostras, quadros=quadros)


def _o_que_a_camera_ve(mundo: Mundo, s: float) -> str:
    """Label of the image the front camera takes at position `s` (it looks ahead)."""
    for p in mundo.problemas:
        if p.posicao_m - 25 <= s <= p.posicao_m + p.extensao_m + 3:
            return p.rotulo
    for sem in mundo.semaforos:
        if sem.apagado and sem.posicao_m - 30 <= s <= sem.posicao_m:
            return "semaforo_apagado"
    for lomb in mundo.lombadas:
        if lomb.posicao_m - 20 <= s <= lomb.posicao_m + 2:
            return "lombada"
    return "nada"


def simular_dia(
    mundo: Mundo,
    rota: Rota,
    banco: BancoImagens,
    *,
    dia: datetime,
    viagens: int = 12,
    veiculos: int = 6,
    id_linha: str = "867",
    seed: int = 1,
) -> list[Viagem]:
    """A day of service: `viagens` trips spread from 06:00, run by `veiculos` different buses."""
    base = dia.replace(hour=6, minute=0, second=0, microsecond=0)
    return [
        simular_viagem(
            mundo, rota, banco,
            id_veiculo=f"SIM-{(i % veiculos) + 1:03d}", id_linha=id_linha,
            inicio=base + timedelta(minutes=45 * i), seed=seed * 1000 + i,
        )
        for i in range(viagens)
    ]
