"""Trajeto de cada equipe pelas ruas: base -> paradas (na ordem escolhida) -> base.

Usa um servidor OSRM (Open Source Routing Machine, roteador de código aberto sobre os dados do OpenStreetMap). O
perfil `driving` segue a malha de ruas e respeita mão única e conversões proibidas, então a linha no mapa e o km
são o que um caminhão percorre. Sem ROTAS_ROTEADOR_URL, usa o servidor público de demonstração do OSRM (uso
justo, sem chave); o cofre (Dados/Fontes de dados.md) o registra como sem garantia e só para poucas chamadas.

Se o roteador não responde (sem rede, testes, limite de uso), a rota cai para linha reta x 1,3 e diz isso em
`trajeto_fonte`: a página mostra o aviso em vez de fingir que segue as ruas.

As respostas boas do roteador ficam num cache em memória do processo, sem limite de tamanho nem expiração.
"""

import asyncio
import logging
import os

import httpx

from app.pre_dado.geo import haversine_m

log = logging.getLogger(__name__)

ROTEADOR_URL = os.environ.get("ROTAS_ROTEADOR_URL", "https://router.project-osrm.org").rstrip("/")
TEMPO_MAX_S = 8.0  # tempo máximo de cada chamada ao roteador, em segundos
FONTE_RUAS = "ruas (OSRM sobre OpenStreetMap, respeita a mão das vias)"
FONTE_RETA = "linha reta (roteador indisponível agora)"
FATOR_RETA = 1.3

# Chave: os pontos arredondados a 5 casas; valor: o resultado do roteador. Só guarda respostas do OSRM.
_cache: dict[tuple, dict] = {}


def _linha_reta(pontos: list[tuple[float, float]]) -> dict:
    """Devolve o trajeto em linha reta entre os pontos, para quando não há roteador.

    Args:
        pontos: `[(lat, lon), ...]` na ordem da visita; pode ser vazia.

    Returns:
        Dicionário com `km` (linha reta x FATOR_RETA, uma casa decimal), `minutos` None, `trajeto` como
        `[[lon, lat], ...]` e `trajeto_fonte` = FONTE_RETA.
    """
    metros = sum(haversine_m(*a, *b) for a, b in zip(pontos, pontos[1:]))
    return {"km": round(metros * FATOR_RETA / 1000, 1), "minutos": None,
            "trajeto": [[lon, lat] for lat, lon in pontos], "trajeto_fonte": FONTE_RETA}


async def trajeto(pontos: list[tuple[float, float]], http: httpx.AsyncClient | None = None) -> dict:
    """Pede ao OSRM o trajeto pelas ruas que passa pelos pontos na ordem; sem resposta, devolve a linha reta.

    Não levanta exceção: falha de rede, HTTP diferente de 200 ou resposta sem rota caem para `_linha_reta`, com
    um aviso no log. Menos de dois pontos também vira linha reta, sem chamar o roteador.

    Args:
        pontos: `[(lat, lon), ...]` na ordem da visita.
        http: Cliente HTTP a reusar (os testes passam um falso); None abre e fecha um cliente só para a chamada.

    Returns:
        Dicionário com `km` (uma casa decimal), `minutos` (tempo de direção pelo roteador, arredondado; None na
        linha reta), `trajeto` como `[[lon, lat], ...]` e `trajeto_fonte` (FONTE_RUAS ou FONTE_RETA).
    """
    if len(pontos) < 2:
        return _linha_reta(pontos)
    chave = tuple((round(a, 5), round(b, 5)) for a, b in pontos)
    if chave in _cache:
        return _cache[chave]
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in pontos)
    url = f"{ROTEADOR_URL}/route/v1/driving/{coords}"
    try:
        cliente = http or httpx.AsyncClient()
        try:
            r = await cliente.get(url, params={"overview": "full", "geometries": "geojson"}, timeout=TEMPO_MAX_S)
        finally:
            if http is None:
                await cliente.aclose()
        dados = r.json()
        if r.status_code != 200 or dados.get("code") != "Ok" or not dados.get("routes"):
            raise ValueError(dados.get("code") or f"HTTP {r.status_code}")
        rota = dados["routes"][0]
        out = {"km": round(rota["distance"] / 1000, 1), "minutos": round(rota["duration"] / 60),
               "trajeto": rota["geometry"]["coordinates"], "trajeto_fonte": FONTE_RUAS}
        _cache[chave] = out
        return out
    except Exception as exc:  # sem rede, limite de uso, resposta ruim: avisa, nunca finge que segue as ruas
        log.warning("router unavailable (%s): straight lines", type(exc).__name__)
        return _linha_reta(pontos)


async def completar(rotas: list[dict], base: dict) -> None:
    """Acrescenta `trajeto`, `trajeto_fonte`, `minutos` e o `km` final a cada rota, alterando-as no lugar.

    As rotas são traçadas em paralelo, uma chamada ao roteador por rota (menos as que vêm do cache). Rota sem
    paradas recebe km 0, trajeto vazio, `minutos` None e `trajeto_fonte` de linha reta.

    Args:
        rotas: Rotas do plano, cada uma com `paradas` na ordem final.
        base: Ponto de saída e de volta, com `lat` e `lon`.
    """
    async def uma(r: dict) -> None:
        """Traça base -> paradas -> base de uma rota e grava o resultado nela."""
        pontos = [(base["lat"], base["lon"]), *((p["lat"], p["lon"]) for p in r["paradas"]), (base["lat"], base["lon"])]
        r.update(await trajeto(pontos) if r["paradas"] else _linha_reta([]))
    await asyncio.gather(*(uma(r) for r in rotas))
