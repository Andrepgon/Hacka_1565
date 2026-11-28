"""Detector de sinal: acha o que foge do normal de cada trecho. Aqui não há LLM.

Pense num trecho de rua como um gráfico: X são os metros ao longo do trajeto, Y é o sinal
(pico vertical, pico lateral, velocidade). O normal do trecho é aprendido com viagens comuns;
uma passagem que sai dessa faixa vira um evento de sinal (`EventoSinal`).

Os semáforos são detectados pelo padrão de velocidade, com as posições vindas do mundo simulado.
"""

import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.pre_dado.models import Amostra, EventoSinal, Viagem


@dataclass(frozen=True)
class Limiares:
    """Limiares do detector de sinal. Os valores são os padrões em uso.

    Attributes:
        celula_m: tamanho de cada célula do trajeto, em metros; o normal é aprendido por célula.
        impacto_min_g: piso em g para um impacto vertical.
        desvio_min_g: piso em g para um desvio lateral.
        fator_sobre_normal: o pico também precisa passar do p95 da célula multiplicado por este fator.
        velocidade_min_kmh: abaixo desta velocidade, em km/h, um pico vertical é frenagem ou lombada,
            não buraco, e não vira evento.
        raio_lombada_m: picos verticais a até esta distância, em metros, de uma lombada conhecida
            não viram evento.
        lentidao_razao: uma célula é lenta quando a velocidade média da viagem fica abaixo desta
            fração da mediana da célula (0.4 = 40%).
        lentidao_min_m: comprimento mínimo, em metros, de células lentas seguidas para virar evento.
        velocidade_normal_min_kmh: células cuja mediana de velocidade fica abaixo disto, em km/h,
            não são julgadas por lentidão.
        raio_semaforo_m: células a até esta distância de um semáforo, em metros, não são julgadas
            por lentidão (ali a lentidão é esperada).
        parada_kmh: abaixo desta velocidade, em km/h, o ônibus conta como parado no semáforo.
        raio_parada_m: distância máxima do semáforo, em metros, para a parada contar.
        semaforo_min_passagens: passagens mínimas no dia para avaliar um semáforo.
        semaforo_taxa_normal_min: fração mínima de passagens que param num dia comum para o
            semáforo ser avaliado.
    """

    celula_m: float = 20.0  # o trajeto é cortado em células deste tamanho
    impacto_min_g: float = 0.45  # piso para impacto vertical
    desvio_min_g: float = 0.35  # piso para desvio lateral
    fator_sobre_normal: float = 1.5  # o pico também precisa passar do p95 do trecho por este fator
    velocidade_min_kmh: float = 15.0  # abaixo disso, o pico vertical é frenagem ou lombada
    raio_lombada_m: float = 15.0
    lentidao_razao: float = 0.4  # lento = abaixo de 40% da velocidade de costume do trecho
    lentidao_min_m: float = 40.0
    velocidade_normal_min_kmh: float = 15.0  # trechos sempre lentos não são julgados
    raio_semaforo_m: float = 40.0  # lentidão tão perto de um semáforo é esperada
    parada_kmh: float = 3.0
    raio_parada_m: float = 25.0
    semaforo_min_passagens: int = 6
    semaforo_taxa_normal_min: float = 0.25


@dataclass
class NormalDoTrecho:
    """Como é um dia comum, por célula do trajeto e por semáforo.

    Attributes:
        celula_m: tamanho da célula, em metros.
        velocidade_p50: célula -> mediana da velocidade, em km/h.
        vertical_p95: célula -> p95 do pico vertical, em g.
        lateral_p95: célula -> p95 do pico lateral, em g.
        taxa_parada: índice do semáforo -> fração das passagens que param.
    """

    celula_m: float
    velocidade_p50: dict[int, float] = field(default_factory=dict)
    vertical_p95: dict[int, float] = field(default_factory=dict)
    lateral_p95: dict[int, float] = field(default_factory=dict)
    taxa_parada: dict[int, float] = field(default_factory=dict)  # índice do semáforo -> fração das passagens que param

    def celula(self, posicao_m: float) -> int:
        """Devolve o índice da célula que contém `posicao_m` metros do trajeto."""
        return int(posicao_m // self.celula_m)


def _p95(values: list[float]) -> float:
    """Devolve o percentil 95 de uma lista não vazia (o valor na posição 95% da lista ordenada)."""
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]


def parou_no_semaforo(viagem: Viagem, posicao_semaforo: float, lim: Limiares) -> bool:
    """Diz se a viagem ficou abaixo de `lim.parada_kmh` a até `lim.raio_parada_m` metros do semáforo.

    Args:
        viagem: a viagem a examinar.
        posicao_semaforo: posição do semáforo, em metros ao longo do trajeto.
        lim: limiares de parada.

    Returns:
        True se alguma amostra perto do semáforo está parada.
    """
    return any(
        abs(a.posicao_m - posicao_semaforo) <= lim.raio_parada_m and a.velocidade_kmh < lim.parada_kmh
        for a in viagem.amostras
    )


def passou_por(viagem: Viagem, posicao_m: float) -> bool:
    """Diz se `posicao_m` fica entre a primeira e a última amostra da viagem (False sem amostras)."""
    return bool(viagem.amostras) and viagem.amostras[0].posicao_m <= posicao_m <= viagem.amostras[-1].posicao_m


def aprender_normal(viagens: list[Viagem], semaforos_m: list[float], lim: Limiares = Limiares()) -> NormalDoTrecho:
    """Aprende o normal do trecho com viagens comuns (histórico sem os problemas de hoje).

    Por célula: mediana da velocidade e p95 dos picos vertical e lateral. Por semáforo: a fração
    das viagens que passaram por ele e pararam.

    Args:
        viagens: viagens de dias comuns.
        semaforos_m: posição de cada semáforo, em metros; o índice na lista identifica o semáforo.
        lim: limiares (tamanho da célula e critério de parada).

    Returns:
        O `NormalDoTrecho`. Células sem amostra e semáforos sem passagem ficam de fora dos dicionários.
    """
    normal = NormalDoTrecho(celula_m=lim.celula_m)
    vel: dict[int, list[float]] = {}
    ver: dict[int, list[float]] = {}
    lat: dict[int, list[float]] = {}
    for viagem in viagens:
        for a in viagem.amostras:
            c = normal.celula(a.posicao_m)
            vel.setdefault(c, []).append(a.velocidade_kmh)
            ver.setdefault(c, []).append(a.pico_vertical_g)
            lat.setdefault(c, []).append(a.pico_lateral_g)
    normal.velocidade_p50 = {c: statistics.median(v) for c, v in vel.items()}
    normal.vertical_p95 = {c: _p95(v) for c, v in ver.items()}
    normal.lateral_p95 = {c: _p95(v) for c, v in lat.items()}
    for i, pos in enumerate(semaforos_m):
        passes = [v for v in viagens if passou_por(v, pos)]
        if passes:
            normal.taxa_parada[i] = sum(parou_no_semaforo(v, pos, lim) for v in passes) / len(passes)
    return normal


def _janela(amostras: list[Amostra], i: int, antes: int = 3, depois: int = 3) -> list[dict]:
    """Devolve as amostras de `i - antes` a `i + depois` como dicionários, para `janela_serie`.

    Args:
        amostras: série da viagem.
        i: índice da amostra do evento.
        antes: quantas amostras (segundos) antes do evento.
        depois: quantas amostras (segundos) depois do evento.

    Returns:
        Até `antes + depois + 1` dicionários com t, posição, velocidade e picos, em ordem.
    """
    return [
        {"t": a.t, "posicao_m": a.posicao_m, "velocidade_kmh": a.velocidade_kmh,
         "pico_vertical_g": a.pico_vertical_g, "pico_lateral_g": a.pico_lateral_g}
        for a in amostras[max(0, i - antes): i + depois + 1]
    ]


def detectar_eventos(
    viagem: Viagem,
    normal: NormalDoTrecho,
    *,
    lombadas_conhecidas_m: list[float],
    semaforos_m: list[float],
    lim: Limiares = Limiares(),
) -> list[EventoSinal]:
    """Devolve os eventos de sinal de uma viagem: impacto vertical, desvio lateral e lentidão anômala.

    Impacto vertical: pico vertical igual ou maior que `impacto_min_g` e que `fator_sobre_normal`
    vezes o p95 da célula, com o ônibus a `velocidade_min_kmh` ou mais e longe de lombada conhecida.
    Desvio lateral: pico lateral igual ou maior que `desvio_min_g` e que `fator_sobre_normal` vezes
    o p95 da célula, em qualquer velocidade. Lentidão: células seguidas, somando `lentidao_min_m` ou mais,
    em que a velocidade média da viagem fica abaixo de `lentidao_razao` vezes a mediana da célula;
    vira um evento só, no meio do trecho lento. Cada amostra pode gerar um evento de cada eixo.

    Args:
        viagem: a viagem a examinar.
        normal: o normal do trecho aprendido em dias comuns.
        lombadas_conhecidas_m: posição das lombadas conhecidas, em metros.
        semaforos_m: posição dos semáforos, em metros; perto deles a lentidão não é julgada.
        lim: limiares do detector.

    Returns:
        Os eventos na ordem em que foram achados (primeiro os picos, depois as lentidões);
        lista vazia quando nada foge do normal.
    """
    eventos: list[EventoSinal] = []

    def novo(tipo: str, a: Amostra, intensidade: float, janela: list[dict]) -> None:
        """Acrescenta a `eventos` um `EventoSinal` da viagem na amostra `a`.

        Args:
            tipo: tipo do evento (ver `EventoTipo`).
            a: amostra onde o evento aconteceu.
            intensidade: valor do evento (g ou razão de velocidade), arredondado a 3 casas.
            janela: trecho da série em volta do evento.
        """
        eventos.append(
            EventoSinal(
                id_evento=f"EVS-{viagem.id_viagem}-{len(eventos):03d}", id_viagem=viagem.id_viagem,
                id_veiculo=viagem.id_veiculo, id_linha=viagem.id_linha,
                evento_datahora=viagem.inicio + timedelta(seconds=a.t),
                latitude=a.latitude, longitude=a.longitude, posicao_m=a.posicao_m,
                velocidade_kmh=a.velocidade_kmh, evento_tipo=tipo, intensidade_valor=round(intensidade, 3),
                janela_serie=janela, simulado_indicador=viagem.simulado,
            )
        )

    for i, a in enumerate(viagem.amostras):
        c = normal.celula(a.posicao_m)
        limite_v = max(lim.impacto_min_g, lim.fator_sobre_normal * normal.vertical_p95.get(c, 0.0))
        perto_de_lombada = any(abs(a.posicao_m - p) <= lim.raio_lombada_m for p in lombadas_conhecidas_m)
        if a.pico_vertical_g >= limite_v and a.velocidade_kmh >= lim.velocidade_min_kmh and not perto_de_lombada:
            novo("impacto_vertical", a, a.pico_vertical_g, _janela(viagem.amostras, i))
        limite_l = max(lim.desvio_min_g, lim.fator_sobre_normal * normal.lateral_p95.get(c, 0.0))
        if a.pico_lateral_g >= limite_l:
            novo("desvio_lateral", a, a.pico_lateral_g, _janela(viagem.amostras, i))

    # Lentidão: células seguidas em que esta viagem andou muito abaixo da velocidade de costume do trecho.
    por_celula: dict[int, list[int]] = {}
    for i, a in enumerate(viagem.amostras):
        por_celula.setdefault(normal.celula(a.posicao_m), []).append(i)
    lentas: list[int] = []
    for c, idx in sorted(por_celula.items()):
        usual = normal.velocidade_p50.get(c, 0.0)
        centro = (c + 0.5) * normal.celula_m
        if usual < lim.velocidade_normal_min_kmh or any(abs(centro - s) <= lim.raio_semaforo_m for s in semaforos_m):
            continue
        media = sum(viagem.amostras[i].velocidade_kmh for i in idx) / len(idx)
        if media < lim.lentidao_razao * usual:
            lentas.append(c)
    trecho: list[int] = []
    for c in lentas + [None]:  # o None no fim fecha o último trecho lento
        if trecho and (c is None or c != trecho[-1] + 1):
            if len(trecho) * normal.celula_m >= lim.lentidao_min_m:
                meio = por_celula[trecho[len(trecho) // 2]]
                i = meio[len(meio) // 2]
                a = viagem.amostras[i]
                razao = a.velocidade_kmh / max(normal.velocidade_p50.get(normal.celula(a.posicao_m), 1.0), 1.0)
                novo("lentidao_anomala", a, razao, _janela(viagem.amostras, i, 5, 5))
            trecho = []
        if c is not None:
            trecho.append(c)
    return eventos


def detectar_semaforos(
    viagens: list[Viagem],
    normal: NormalDoTrecho,
    *,
    semaforos_m: list[float],
    dia: datetime,
    lim: Limiares = Limiares(),
) -> list[EventoSinal]:
    """Devolve um evento por semáforo onde os ônibus costumam parar e hoje nenhum parou (provável semáforo apagado).

    Só avalia o semáforo com pelo menos `semaforo_min_passagens` passagens no dia e taxa de parada
    normal de pelo menos `semaforo_taxa_normal_min`. Olha o dia inteiro de uma vez: uma única
    parada em qualquer passagem do dia descarta o evento.

    O evento é do dia, não de uma viagem: `id_viagem` vale "dia" e `id_veiculo` vale "varios".
    A data e a posição da amostra vêm da última viagem que passou; `intensidade_valor` é o número
    de passagens e `janela_serie` traz um único dicionário com passagens, paradas (0), taxa de
    parada normal e ônibus.

    Args:
        viagens: as viagens do dia.
        normal: o normal do trecho, com a taxa de parada de cada semáforo.
        semaforos_m: posição dos semáforos, em metros, na mesma ordem usada para aprender o normal.
        dia: o dia avaliado; entra no id do evento ("EVS-AAAAMMDD-SEM00").
        lim: limiares do detector.

    Returns:
        Um `EventoSinal` do tipo "semaforo_sem_parada" por semáforo suspeito, na ordem de
        `semaforos_m`; lista vazia quando não há suspeita.
    """
    eventos: list[EventoSinal] = []
    for i, pos in enumerate(semaforos_m):
        passes = [v for v in viagens if passou_por(v, pos)]
        if len(passes) < lim.semaforo_min_passagens or normal.taxa_parada.get(i, 0.0) < lim.semaforo_taxa_normal_min:
            continue
        if any(parou_no_semaforo(v, pos, lim) for v in passes):
            continue
        ultimo = passes[-1]
        a = min(ultimo.amostras, key=lambda x: abs(x.posicao_m - pos))
        eventos.append(
            EventoSinal(
                id_evento=f"EVS-{dia:%Y%m%d}-SEM{i:02d}", id_viagem="dia", id_veiculo="varios",
                id_linha=ultimo.id_linha, evento_datahora=ultimo.inicio + timedelta(seconds=a.t),
                latitude=a.latitude, longitude=a.longitude, posicao_m=pos, velocidade_kmh=a.velocidade_kmh,
                evento_tipo="semaforo_sem_parada", intensidade_valor=float(len(passes)),
                janela_serie=[{"passagens": len(passes), "paradas": 0,
                               "taxa_parada_normal": round(normal.taxa_parada[i], 2),
                               "veiculos": sorted({v.id_veiculo for v in passes})}],
                simulado_indicador=all(v.simulado for v in passes),
            )
        )
    return eventos
