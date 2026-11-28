"""Small geography helpers: distance on the globe and positions along a route."""

import bisect
import json
import math
from pathlib import Path

EARTH_RADIUS_M = 6_371_000.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance in meters between two WGS-84 points."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


class Rota:
    """A bus line path: ordered points plus the distance travelled up to each one."""

    def __init__(self, pontos: list[tuple[float, float]], linha: str = "", nome: str = ""):
        if len(pontos) < 2:
            raise ValueError("a route needs at least two points")
        self.pontos = pontos
        self.linha, self.nome = linha, nome
        self.acumulado = [0.0]
        for (la1, lo1), (la2, lo2) in zip(pontos, pontos[1:]):
            self.acumulado.append(self.acumulado[-1] + haversine_m(la1, lo1, la2, lo2))

    @property
    def comprimento_m(self) -> float:
        return self.acumulado[-1]

    def ponto(self, posicao_m: float) -> tuple[float, float]:
        """(lat, lon) at `posicao_m` meters from the start, clamped to the route."""
        s = min(max(posicao_m, 0.0), self.comprimento_m)
        i = min(bisect.bisect_right(self.acumulado, s), len(self.pontos) - 1)
        s0, s1 = self.acumulado[i - 1], self.acumulado[i]
        f = 0.0 if s1 == s0 else (s - s0) / (s1 - s0)
        (la0, lo0), (la1, lo1) = self.pontos[i - 1], self.pontos[i]
        return la0 + f * (la1 - la0), lo0 + f * (lo1 - lo0)


    def projetar(self, lat: float, lon: float, passo_m: float = 10.0) -> float:
        """Approximate position along the route (meters) of the point nearest to (lat, lon)."""
        steps = int(self.comprimento_m // passo_m) + 1
        return min((i * passo_m for i in range(steps)), key=lambda s: haversine_m(lat, lon, *self.ponto(s)))


def carregar_rota(path: Path) -> Rota:
    data = json.loads(path.read_text(encoding="utf-8"))
    return Rota([(p[0], p[1]) for p in data["pontos"]], linha=data.get("linha", ""), nome=data.get("nome", ""))
