"""Street and neighbourhood of a point, from the city's official street layer.

Source: Prefeitura do Rio, ArcGIS layer CadLog/Trechos_Logradouros (fields `completo`,
`bairro`). Optional: any failure returns None and the occurrence is written without address.
"""

import logging

import httpx

log = logging.getLogger(__name__)

CAMADA = "https://pgeo3.rio.rj.gov.br/arcgis/rest/services/CadLog/Trechos_Logradouros/FeatureServer/0/query"


def geocodificador_oficial(http: httpx.AsyncClient, raio_m: int = 30, timeout_s: float = 6.0):
    cache: dict[tuple[float, float], dict | None] = {}

    async def geocodificar(lat: float, lon: float) -> dict | None:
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
        except Exception as exc:  # network, blocked socket in tests, layer offline
            log.warning("official street lookup failed (%s)", type(exc).__name__)
            cache[key] = None
        return cache[key]

    return geocodificar
