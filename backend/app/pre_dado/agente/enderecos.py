"""Logradouro e bairro de um ponto, pela camada oficial de logradouros da Prefeitura.

Fonte: Prefeitura do Rio, camada ArcGIS CadLog/Trechos_Logradouros (campos `completo` e
`bairro`), consultada ao vivo pela rede. É opcional: qualquer falha devolve None e a
ocorrência é gravada sem endereço. Usado por POST /api/pre-dado/dias quando
`enderecos=True` (o padrão).
"""

import logging

import httpx

log = logging.getLogger(__name__)

CAMADA = "https://pgeo3.rio.rj.gov.br/arcgis/rest/services/CadLog/Trechos_Logradouros/FeatureServer/0/query"


def geocodificador_oficial(http: httpx.AsyncClient, raio_m: int = 30, timeout_s: float = 6.0):
    """Cria uma função de geocodificação reversa com cache próprio e a devolve.

    Args:
        http: Cliente HTTP compartilhado do app.
        raio_m: Distância de busca do trecho de logradouro em volta do ponto, em metros.
        timeout_s: Tempo máximo de cada consulta, em segundos.

    Returns:
        Uma função assíncrona `geocodificar(lat, lon)`, no formato de
        `percepcao.Geocodificador`.
    """
    cache: dict[tuple[float, float], dict | None] = {}

    async def geocodificar(lat: float, lon: float) -> dict | None:
        """Consulta a camada oficial e devolve o logradouro e o bairro do ponto.

        O cache usa lat e lon arredondadas a 4 casas e guarda também as falhas, que não
        são consultadas de novo pela mesma função. Pede um registro só
        (`resultRecordCount=1`) e devolve o primeiro.

        Args:
            lat: Latitude, em graus (WGS 84).
            lon: Longitude, em graus (WGS 84).

        Returns:
            {"logradouro": ..., "bairro": ...}, com os campos `completo` e `bairro` da camada;
            None quando nenhum trecho está no raio ou a consulta falha (rede, socket
            bloqueado nos testes, camada fora do ar). A falha não é propagada.
        """
        key = (round(lat, 4), round(lon, 4))
        if key in cache:
            return cache[key]
        params = {
            "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects", "distance": str(raio_m), "units": "esriSRUnit_Meter",
            "outFields": "cl,completo,bairro", "returnGeometry": "false", "resultRecordCount": "1", "f": "json",
        }
        try:
            resp = await http.get(CAMADA, params=params, timeout=timeout_s)
            resp.raise_for_status()
            features = resp.json().get("features") or []
            attrs = features[0]["attributes"] if features else None
            cache[key] = {"logradouro": attrs.get("completo"), "bairro": attrs.get("bairro")} if attrs else None
        except Exception as exc:  # rede, socket bloqueado nos testes, camada fora do ar
            log.warning("official street lookup failed (%s)", type(exc).__name__)
            cache[key] = None
        return cache[key]

    return geocodificar
