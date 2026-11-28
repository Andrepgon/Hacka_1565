"""Funções pequenas de geografia: distância no globo e posição ao longo de um trajeto.

Apesar de morar no pré-dado, é usado também pelo pós-dado, por `app/rotas/` e por scripts.
"""

import bisect
import json
import math
from pathlib import Path

# Raio médio da Terra, em metros.
EARTH_RADIUS_M = 6_371_000.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Devolve a distância em metros entre dois pontos WGS-84 (fórmula de haversine, Terra esférica).

    Args:
        lat1: latitude do primeiro ponto, em graus.
        lon1: longitude do primeiro ponto, em graus.
        lat2: latitude do segundo ponto, em graus.
        lon2: longitude do segundo ponto, em graus.

    Returns:
        A distância pelo arco do globo, em metros.
    """
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


class Rota:
    """Trajeto de uma linha de ônibus: pontos em ordem e a distância percorrida até cada um.

    Attributes:
        pontos: pontos (lat, lon) do trajeto, em graus, na ordem em que o ônibus passa.
        linha: código da linha, por exemplo "867".
        nome: nome da linha, por exemplo "Barra de Guaratiba - Terminal Campo Grande".
        acumulado: metros percorridos desde o primeiro ponto até cada ponto de `pontos`
            (começa em 0.0 e tem o mesmo tamanho de `pontos`).
    """

    def __init__(self, pontos: list[tuple[float, float]], linha: str = "", nome: str = ""):
        """Guarda os pontos e calcula a distância acumulada até cada um.

        Args:
            pontos: pontos (lat, lon) do trajeto, em graus e em ordem.
            linha: código da linha.
            nome: nome da linha.

        Raises:
            ValueError: o trajeto tem menos de dois pontos.
        """
        if len(pontos) < 2:
            raise ValueError("a route needs at least two points")
        self.pontos = pontos
        self.linha, self.nome = linha, nome
        self.acumulado = [0.0]
        for (la1, lo1), (la2, lo2) in zip(pontos, pontos[1:]):
            self.acumulado.append(self.acumulado[-1] + haversine_m(la1, lo1, la2, lo2))

    @property
    def comprimento_m(self) -> float:
        """Comprimento total do trajeto, em metros."""
        return self.acumulado[-1]

    def ponto(self, posicao_m: float) -> tuple[float, float]:
        """Devolve o ponto (lat, lon) a `posicao_m` metros do início do trajeto.

        Interpola em linha reta entre os dois pontos vizinhos do trajeto.

        Args:
            posicao_m: metros desde o início. Valores fora de [0, comprimento_m] são levados
                para a ponta mais próxima.

        Returns:
            A tupla (lat, lon) em graus.
        """
        s = min(max(posicao_m, 0.0), self.comprimento_m)
        i = min(bisect.bisect_right(self.acumulado, s), len(self.pontos) - 1)
        s0, s1 = self.acumulado[i - 1], self.acumulado[i]
        f = 0.0 if s1 == s0 else (s - s0) / (s1 - s0)
        (la0, lo0), (la1, lo1) = self.pontos[i - 1], self.pontos[i]
        return la0 + f * (la1 - la0), lo0 + f * (lo1 - lo0)


    def projetar(self, lat: float, lon: float, passo_m: float = 10.0) -> float:
        """Devolve a posição aproximada, em metros desde o início, do ponto do trajeto mais perto de (lat, lon).

        Testa uma posição a cada `passo_m` metros e fica com a mais próxima, então a resposta tem a
        resolução do passo. O custo cresce com o comprimento do trajeto dividido pelo passo.

        Args:
            lat: latitude do ponto, em graus.
            lon: longitude do ponto, em graus.
            passo_m: distância entre as posições testadas, em metros.

        Returns:
            Um múltiplo de `passo_m` entre 0 e o comprimento do trajeto.
        """
        steps = int(self.comprimento_m // passo_m) + 1
        return min((i * passo_m for i in range(steps)), key=lambda s: haversine_m(lat, lon, *self.ponto(s)))


def carregar_rota(path: Path) -> Rota:
    """Lê um arquivo JSON de trajeto e devolve a `Rota`.

    Args:
        path: arquivo JSON com a chave `pontos` (lista de [lat, lon]) e, opcionais, `linha` e `nome`,
            como `data/sim/rota.json`.

    Returns:
        A `Rota` com os pontos, a linha e o nome do arquivo.

    Raises:
        ValueError: o arquivo tem menos de dois pontos.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    return Rota([(p[0], p[1]) for p in data["pontos"]], linha=data.get("linha", ""), nome=data.get("nome", ""))
