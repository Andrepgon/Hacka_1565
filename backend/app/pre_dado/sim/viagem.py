"""Viagens de ônibus simuladas sobre o mundo: velocidade, picos do acelerômetro e quadros da câmera.

Uma amostra por segundo, como um equipamento de bordo informaria: posição, velocidade e o pico de
aceleração vertical e lateral naquele segundo. Com a mesma seed, a viagem sai sempre igual.
Os números de velocidade, espera e pico abaixo são parâmetros do simulador.
"""

import random
from datetime import datetime, timedelta

from app.pre_dado.geo import Rota
from app.pre_dado.models import Amostra, Quadro, Viagem
from app.pre_dado.sim.mundo import DESVIAVEL, OBSTACULO, VERTICAL, ZONA_LENTA, BancoImagens, Mundo

ESPACO_QUADROS_M = 20.0  # um quadro a cada 20 m
ERRO_GPS_M = 3.0  # desvio padrão do erro de posição, em metros
# O motorista que vê o buraco desvia; em uma de cada quatro passagens não consegue. O desvio deixa
# um pico lateral acima do limite do detector, por isso o desvio lateral também é evidência de buraco.
CHANCE_DE_PEGAR_BURACO = 0.25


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
    """Simula uma viagem de ônibus do início do trajeto até o fim do mundo simulado.

    A cada segundo, o ônibus anda na velocidade de cruzeiro do motorista e reduz em alagamento,
    obstáculo, lombada e semáforo. Semáforo funcionando fecha em parte das viagens e o ônibus
    espera; semáforo apagado faz o ônibus cruzar devagar sem parar. Problemas verticais dão pico
    vertical quando a roda cai e pico lateral quando o motorista desvia; obstáculos dão pico lateral.
    A posição informada leva erro de GPS. A viagem termina no fim do trecho ou depois de 3 horas.

    Args:
        mundo: mundo simulado com problemas, semáforos e lombadas.
        rota: trajeto da linha, para converter metros em lat/lon.
        banco: banco de imagens de onde saem os quadros da câmera.
        id_veiculo: id do ônibus.
        id_linha: código da linha.
        inicio: data e hora de saída.
        seed: semente do sorteio; a mesma seed repete a mesma viagem.

    Returns:
        A `Viagem` com uma amostra por segundo e um quadro a cada `ESPACO_QUADROS_M` metros.
    """
    rng = random.Random(seed)
    fim = min(mundo.extensao_m, rota.comprimento_m)
    cruzeiro = rng.uniform(28, 38) / 3.6  # m/s; cada motorista tem um ritmo
    # Semáforos fechados que esta viagem pega (segundos que ainda faltam de espera) e os problemas
    # verticais em que a roda cai. O buraco é visto e desviado quase sempre; o tampão de bueiro e a
    # obra mal fechada, não: a chance de cair cresce com a severidade.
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
                alvo = min(alvo, 18 / 3.6)  # semáforo apagado: cruza com cuidado e nunca espera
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
                    # Desviou: o eixo lateral sente a manobra (maior quanto maior o buraco).
                    pico_l = max(pico_l, 0.36 + 0.2 * p.severidade + rng.gauss(0, 0.04))
                else:
                    pico_l = max(pico_l, rng.uniform(0.15, 0.3))  # a roda passou ao lado por acaso
            elif p.rotulo in OBSTACULO:
                pico_l = max(pico_l, 0.4 + 0.3 * p.severidade + rng.gauss(0, 0.04))
        for lomb in mundo.lombadas:
            if s < lomb.posicao_m <= s_novo:
                pico_v = max(pico_v, 0.45 * min(1.6, kmh / 10) + rng.gauss(0, 0.05))
        if rng.random() < 0.0015:  # carga solta, porta batendo, falha do sensor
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
    """Devolve o rótulo da imagem que a câmera frontal tira na posição `s`.

    A câmera olha para a frente, então vê o problema alguns metros antes de chegar nele.
    A ordem de prioridade é problema, semáforo apagado e lombada; sem nenhum, "nada".

    Args:
        mundo: mundo simulado.
        s: posição real do ônibus, em metros ao longo do trajeto (sem erro de GPS).

    Returns:
        Um rótulo de `catalogo.ROTULOS`, "lombada" ou "nada".
    """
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
    """Simula um dia de serviço e devolve as viagens em ordem de saída.

    As viagens saem a cada 45 minutos a partir das 6h e se revezam entre `veiculos` ônibus
    ("SIM-001", "SIM-002"...). A viagem i usa a seed `seed * 1000 + i`.

    Args:
        mundo: mundo simulado do dia.
        rota: trajeto da linha.
        banco: banco de imagens dos quadros.
        dia: o dia simulado; só a data conta, a hora é trocada por 6h.
        viagens: quantas viagens simular.
        veiculos: quantos ônibus diferentes fazem as viagens.
        id_linha: código da linha; o padrão "867" é a linha Barra de Guaratiba - Terminal Campo Grande,
            cujo trajeto está em `data/sim/rota.json`.
        seed: seed do dia.

    Returns:
        A lista de `viagens` viagens simuladas, da primeira à última saída.
    """
    base = dia.replace(hour=6, minute=0, second=0, microsecond=0)
    return [
        simular_viagem(
            mundo, rota, banco,
            id_veiculo=f"SIM-{(i % veiculos) + 1:03d}", id_linha=id_linha,
            inicio=base + timedelta(minutes=45 * i), seed=seed * 1000 + i,
        )
        for i in range(viagens)
    ]
