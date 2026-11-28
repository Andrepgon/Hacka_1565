"""Street-following route geometry for each crew: base -> stops (in the chosen order) -> base.

Uses an OSRM server (open-source router on OpenStreetMap data). Its `driving` profile follows the street network
and respects one-way streets and turn restrictions, so the line on the map and the km are what a truck drives.
Default: the public OSRM demo server (fair-use, no key); set ROTAS_ROTEADOR_URL to use another one.

If the router does not answer (offline, tests, rate limit), the route falls back to straight lines and says so in
`trajeto_fonte`: the page shows the warning instead of pretending it follows the streets.
"""

import asyncio
import logging
import os

import httpx

from app.pre_dado.geo import haversine_m

log = logging.getLogger(__name__)

ROTEADOR_URL = os.environ.get("ROTAS_ROTEADOR_URL", "https://router.project-osrm.org").rstrip("/")
TEMPO_MAX_S = 8.0
FONTE_RUAS = "ruas (OSRM sobre OpenStreetMap, respeita a mão das vias)"
FONTE_RETA = "linha reta (roteador indisponível agora)"
FATOR_RETA = 1.3

_cache: dict[tuple, dict] = {}


def _linha_reta(pontos: list[tuple[float, float]]) -> dict:
    metros = sum(haversine_m(*a, *b) for a, b in zip(pontos, pontos[1:]))
    return {"km": round(metros * FATOR_RETA / 1000, 1), "minutos": None,
            "trajeto": [[lon, lat] for lat, lon in pontos], "trajeto_fonte": FONTE_RETA}


async def trajeto(pontos: list[tuple[float, float]], http: httpx.AsyncClient | None = None) -> dict:
    """`pontos` = [(lat, lon), ...] in visiting order. Returns km, minutes, [lon, lat] line and its source."""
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
    except Exception as exc:  # offline, rate-limited, bad answer: say it, never fake it
        log.warning("router unavailable (%s): straight lines", type(exc).__name__)
        return _linha_reta(pontos)


async def completar(rotas: list[dict], base: dict) -> None:
    """Adds `trajeto`, `trajeto_fonte`, `minutos` and the real `km` to every route, in parallel."""
    async def uma(r: dict) -> None:
        pontos = [(base["lat"], base["lon"]), *((p["lat"], p["lon"]) for p in r["paradas"]), (base["lat"], base["lon"])]
        r.update(await trajeto(pontos) if r["paradas"] else _linha_reta([]))
    await asyncio.gather(*(uma(r) for r in rotas))
