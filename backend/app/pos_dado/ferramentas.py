"""What the pós-dado agent can look up before deciding. Plain functions (code decides the facts);
`ESQUEMAS` exposes them to the LLM as tools. None of them writes anything.
"""

import csv
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache

from app.pos_dado.models import Chamado
from app.pos_dado.store import MemoryPosDadoStore
from app.pre_dado.catalogo import CATALOGO_CSV, DATA_DIR
from app.pre_dado.db.store import PreDadoStore
from app.pre_dado.geo import haversine_m
from app.pre_dado.models import Ocorrencia

RAIO_DUPLICATA_M = 30.0

# Official deadlines (Carta de Serviços / 1746) override the approximate catalogue.
PRAZO_OFICIAL_DIAS_UTEIS = {
    14: (6, "Carta de Serviços da Seconserva: reparo de buraco na pista, 6 dias úteis"),
    16: (15, "Carta de Serviços: fiscalização de obras de concessionárias, 15 dias úteis"),
    40: (3, "1746: reparo de sinal de trânsito, 3 dias"),
}

# Roads not maintained by the city through the 1746 (vault: "Órgãos por tema").
VIAS_ESPECIAIS = [
    (("linha amarela", "carlos lacerda"), "LAMSA",
     "Linha Amarela: concessão municipal da Lamsa (serviço próprio no 1746)"),
    (("presidente dutra",), "RIOSP (ANTT)", "Via Dutra (BR-116): concessão federal da RioSP, fora do 1746"),
    (("transolimpica", "transolímpica"), "VIARIO", "Transolímpica: concessão da ViaRio"),
]


@lru_cache
def _prazos_catalogo() -> dict[int, int]:
    with CATALOGO_CSV.open(encoding="utf-8", newline="") as fh:
        return {int(r["id"]): int(r["prazo_dias"]) for r in csv.DictReader(fh) if r.get("prazo_dias")}


def somar_dias_uteis(inicio: date, dias: int) -> date:
    """Weekdays only (holidays not handled: stated in the README)."""
    d, n = inicio, 0
    while n < dias:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return d


@dataclass
class Jurisdicao:
    orgao: str
    servico: str
    prazo_dias_uteis: int | None
    fonte_prazo: str
    via_especial: str | None = None


def jurisdicao(oc: Ocorrencia) -> Jurisdicao:
    via = (oc.logradouro or "").lower()
    for nomes, orgao, nota in VIAS_ESPECIAIS:
        if any(n in via for n in nomes):
            return Jurisdicao(orgao=orgao, servico=oc.subtipo, prazo_dias_uteis=None,
                              fonte_prazo="definido no contrato de concessão", via_especial=nota)
    if oc.subtipo_id in PRAZO_OFICIAL_DIAS_UTEIS:
        dias, fonte = PRAZO_OFICIAL_DIAS_UTEIS[oc.subtipo_id]
    else:
        dias, fonte = _prazos_catalogo().get(oc.subtipo_id), "catálogo do time (aproximado)"
    return Jurisdicao(orgao=oc.orgao_sugerido, servico=oc.subtipo, prazo_dias_uteis=dias, fonte_prazo=fonte)


def chamados_proximos(oc: Ocorrencia, pos: MemoryPosDadoStore, raio_m: float = RAIO_DUPLICATA_M) -> list[Chamado]:
    """Open tickets of the same service within `raio_m` (a citizen or another bus already reported it)."""
    return [
        c for c in pos.chamados.values()
        if c.status in ("aberto", "reaberto") and c.servico == oc.subtipo and c.ocorrencia_id != oc.id
        and haversine_m(c.lat, c.lon, oc.lat, oc.lon) <= raio_m
    ]


async def evidencia(oc: Ocorrencia, pre: PreDadoStore, limite: int = 3) -> dict:
    """What the sensors actually saw: a few camera detections and signal events."""
    ev = oc.evidencias or {}
    capturas, eventos = [], []
    for cid in (ev.get("capturas") or [])[-limite:]:
        cap = await pre.obter_captura(cid)
        if cap is not None:
            capturas.append({"id": cid, "imagem_url": cap.imagem_url,
                             "deteccoes": [{"rotulo": d.rotulo, "confianca": d.confianca_proporcao,
                                            "modelo": d.modelo_nome} for d in cap.deteccoes][:3]})
    for eid in (ev.get("eventos") or [])[-limite:]:
        e = await pre.obter_evento(eid)
        if e is not None:
            eventos.append({"id": eid, "tipo": e.evento_tipo, "intensidade": e.intensidade_valor,
                            "velocidade_kmh": e.velocidade_kmh})
    return {"capturas": capturas, "eventos": eventos,
            "veiculos": ev.get("veiculos", []), "linhas": ev.get("linhas", [])}


GTFS_IMPACTO = DATA_DIR / "gtfs_impacto.json"  # built by scripts/gtfs_impacto.py (real SMTR GTFS)
DIST_MAX_TRECHO_M = 80.0


@lru_cache
def _trechos_gtfs() -> list[dict]:
    if not GTFS_IMPACTO.exists():
        return []
    return json.loads(GTFS_IMPACTO.read_text(encoding="utf-8")).get("trechos", [])


def viagens_no_ponto(lat: float, lon: float) -> tuple[int | None, list[str]]:
    """Weekday bus trips (all lines) on the stretch nearest to the point, from the SMTR GTFS."""
    melhor, dist = None, DIST_MAX_TRECHO_M
    for t in _trechos_gtfs():
        d = haversine_m(lat, lon, t["lat"], t["lon"])
        if d <= dist:
            melhor, dist = t, d
    return (melhor["viagens_dia_util"], melhor["linhas"]) if melhor else (None, [])


def impacto_onibus(oc: Ocorrencia) -> dict:
    """Who suffers the problem: weekday trips and lines on the stretch (real GTFS) and the
    buses that actually passed (pre-dado row, SIMULATED)."""
    viagens, linhas = viagens_no_ponto(oc.lat, oc.lon)
    return {
        "viagens_dia_util_gtfs": viagens,
        "linhas_gtfs": linhas,
        "fonte_gtfs": "GTFS SMTR (dado real)" if viagens is not None else "trecho fora do recorte do GTFS",
        "veiculos_distintos": oc.veiculos_distintos,
        "passagens_total": oc.passagens_total,
        "passagens_com_sinal": oc.passagens_com_sinal,
    }


def resumo_ocorrencia(oc: Ocorrencia) -> dict:
    """The row as the LLM sees it (no internal ids beyond the occurrence id)."""
    return {
        "id": oc.id, "status": oc.status, "subtipo": oc.subtipo, "categoria": oc.categoria,
        "orgao_sugerido": oc.orgao_sugerido, "logradouro": oc.logradouro, "bairro": oc.bairro,
        "score": oc.score, "passagens_total": oc.passagens_total, "passagens_com_sinal": oc.passagens_com_sinal,
        "passagens_com_accel": oc.passagens_com_accel, "passagens_com_camera": oc.passagens_com_camera,
        "veiculos_distintos": oc.veiculos_distintos, "confianca_visao": oc.confianca_visao,
        "intensidade_sinal_g": oc.intensidade_sinal_g, "velocidade_media_kmh": oc.velocidade_media_kmh,
        "motivo_pre_dado": oc.motivo, "primeira_vez_em": oc.primeira_vez_em.isoformat(),
        "simulado": oc.simulado,
    }


def para_json(obj) -> str:
    def conv(o):
        if isinstance(o, (date, datetime)):
            return o.isoformat()
        if hasattr(o, "__dict__"):
            return o.__dict__
        return str(o)
    return json.dumps(obj, ensure_ascii=False, default=conv)


def _tool(name: str, description: str, properties: dict | None = None, required: list[str] | None = None) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties or {}, "required": required or [],
                       "additionalProperties": False}}}


ESQUEMAS = [
    _tool("buscar_evidencia", "Detecções de câmera e eventos de sinal que formam esta ocorrência."),
    _tool("chamados_proximos", "Chamados abertos do mesmo serviço a até 30 m (duplicata)."),
    _tool("verificar_jurisdicao", "Órgão responsável, serviço do 1746, prazo em dias úteis e se a via é concedida."),
    _tool("impacto_onibus", "Ônibus e linhas que passaram no ponto e quantas passagens tiveram sinal."),
    _tool(
        "decidir",
        "Registra a decisão final sobre a ocorrência. Chame uma vez, depois de consultar o que precisar.",
        {
            "acao": {"type": "string", "enum": ["abrir_chamado", "anexar", "revisao_humana", "descartar"]},
            "motivo": {"type": "string", "description": "Uma ou duas frases, citando os números que pesaram."},
            "texto_chamado": {"type": "string",
                              "description": "Texto do chamado para o órgão (vazio se não abrir)."},
        },
        ["acao", "motivo", "texto_chamado"],
    ),
]
