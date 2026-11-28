"""Consultas que o agente de julgamento faz antes de decidir.

São funções comuns: o código apura os fatos (evidência, chamados próximos, órgão e prazo,
impacto nos ônibus). `ESQUEMAS` expõe essas consultas ao LLM (modelo de linguagem) como
ferramentas. Nenhuma função daqui escreve nada.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache

from app import protocolos as P
from app.pos_dado.models import Chamado
from app.pos_dado.store import MemoryPosDadoStore
from app.pre_dado.catalogo import DATA_DIR
from app.pre_dado.db.store import PreDadoStore
from app.pre_dado.geo import haversine_m
from app.pre_dado.models import Ocorrencia

# Duplicata é o mesmo serviço a até 30 m (cofre: "Agente 1 - Sentinela", que cita o raio por
# categoria do FixMyStreet como referência).
RAIO_DUPLICATA_M = 30.0


@dataclass
class Jurisdicao:
    """Quem responde pela ocorrência, por qual serviço e em que prazo, pela tabela de protocolos.

    Attributes:
        orgao: órgão responsável, ou a concessionária numa via concedida, ou o `orgao_sugerido`
            do pré-dado quando o subtipo não tem protocolo na tabela.
        servico: nome oficial do serviço (`servico_oficial` em protocolos_prefeitura.csv), ou o
            nome do subtipo da ocorrência quando não há protocolo.
        prazo_dias_uteis: prazo em dias úteis; None em via concedida, sem protocolo ou quando o
            prazo da tabela não é em dias úteis.
        fonte_prazo: de onde vem o prazo: "Carta de Serviços: <prazo>", "definido no contrato de
            concessão" ou "sem protocolo na tabela".
        via_especial: nota sobre a via concedida (Linha Amarela, Dutra, Transolímpica); None nas
            demais vias.
        prazo_texto: prazo por extenso (ex.: "6 dias úteis"); em via concedida ou sem protocolo,
            o mesmo texto de `fonte_prazo`.
        fonte_url: URL do serviço oficial; só preenchida quando há protocolo e a via não é concedida.
            Vira `Chamado.fonte_protocolo`.
    """

    orgao: str
    servico: str
    prazo_dias_uteis: int | None
    fonte_prazo: str
    via_especial: str | None = None
    prazo_texto: str = ""
    fonte_url: str | None = None


def jurisdicao(oc: Ocorrencia) -> Jurisdicao:
    """Devolve órgão, serviço oficial e prazo da ocorrência, por regra da tabela de protocolos.

    O órgão nunca vem do LLM: vem de `app.protocolos`. A via é conferida primeiro: numa via
    concedida, o órgão vira a concessionária e o prazo fica "definido no contrato de concessão",
    mesmo que o subtipo tenha protocolo. Se o subtipo não estiver na tabela, mantém o
    `orgao_sugerido` e o nome do subtipo do pré-dado e diz que não há protocolo.

    Args:
        oc: ocorrência do pré-dado; usa `logradouro`, `subtipo_id`, `subtipo` e `orgao_sugerido`.

    Returns:
        A jurisdição da ocorrência. Nunca levanta `ProtocoloDesconhecido`.
    """
    especial = P.via_especial(oc.logradouro)
    try:
        prot = P.protocolo(oc.subtipo_id)
    except P.ProtocoloDesconhecido:
        prot = None
    if especial:
        responsavel, nota = especial
        return Jurisdicao(orgao=responsavel, servico=prot.servico_oficial if prot else oc.subtipo,
                          prazo_dias_uteis=None, fonte_prazo="definido no contrato de concessão",
                          via_especial=nota, prazo_texto="definido no contrato de concessão")
    if prot is None:  # fora da tabela: mantém a sugestão do pré-dado e diz que o prazo é desconhecido
        return Jurisdicao(orgao=oc.orgao_sugerido, servico=oc.subtipo, prazo_dias_uteis=None,
                          fonte_prazo="sem protocolo na tabela", prazo_texto="sem protocolo na tabela")
    return Jurisdicao(orgao=prot.orgao, servico=prot.servico_oficial, prazo_dias_uteis=prot.prazo_dias_uteis,
                      fonte_prazo=f"Carta de Serviços: {prot.prazo_texto}", prazo_texto=prot.prazo_texto,
                      fonte_url=prot.fonte_url)


def chamados_proximos(oc: Ocorrencia, pos: MemoryPosDadoStore, raio_m: float = RAIO_DUPLICATA_M) -> list[Chamado]:
    """Devolve os chamados abertos ou reabertos do mesmo serviço perto da ocorrência.

    Um chamado entra na lista quando está "aberto" ou "reaberto", não é da própria ocorrência,
    fica a até `raio_m` metros e tem `Chamado.servico` igual a `oc.subtipo`. A comparação é por
    nome: `Chamado.servico` guarda o nome oficial da tabela de protocolos, e `oc.subtipo` o nome
    do catálogo de subtipos. A duplicata só é reconhecida quando o nome em
    protocolos_prefeitura.csv coincide com o do catálogo de subtipos (ou quando o chamado foi
    aberto sem protocolo e guardou o nome do subtipo).

    Args:
        oc: ocorrência sendo julgada.
        pos: store do pós-dado com os chamados.
        raio_m: distância máxima em metros entre o chamado e a ocorrência.

    Returns:
        Os chamados na ordem em que estão no store; lista vazia se não houver nenhum.
    """
    return [
        c for c in pos.chamados.values()
        if c.status in ("aberto", "reaberto") and c.servico == oc.subtipo and c.ocorrencia_id != oc.id
        and haversine_m(c.lat, c.lon, oc.lat, oc.lon) <= raio_m
    ]


async def evidencia(oc: Ocorrencia, pre: PreDadoStore, limite: int = 3) -> dict:
    """Devolve o que os sensores viram: algumas capturas de câmera e eventos de sinal da ocorrência.

    Lê os ids guardados em `oc.evidencias` e busca cada um no store do pré-dado. Ids que não
    existem mais são ignorados.

    Args:
        oc: ocorrência com `evidencias` no formato {"capturas": [...], "eventos": [...],
            "veiculos": [...], "linhas": [...]}.
        pre: store do pré-dado, de onde vêm as capturas e os eventos de sinal.
        limite: quantos ids do fim de cada lista (capturas e eventos) ler.

    Returns:
        Dicionário com "capturas" (id, `imagem_url` e até 3 detecções com rótulo, confiança e
        modelo), "eventos" (id, tipo, intensidade e velocidade em km/h), "veiculos" e "linhas".
    """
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


# Gerado por scripts/gtfs_impacto.py a partir do GTFS (dados de horário do transporte) real da SMTR.
GTFS_IMPACTO = DATA_DIR / "gtfs_impacto.json"
# Distância máxima, em metros, entre o ponto e o trecho do GTFS; mais longe, o ponto fica sem impacto.
DIST_MAX_TRECHO_M = 80.0


@lru_cache
def _trechos_gtfs() -> list[dict]:
    """Devolve os trechos de `gtfs_impacto.json`, lidos uma vez só e guardados em cache.

    Também é usada por `app/rotas/horario.py`.

    Returns:
        Lista de trechos com "lat", "lon", "viagens_dia_util" e "linhas"; lista vazia se o
        arquivo não existir.
    """
    if not GTFS_IMPACTO.exists():
        return []
    return json.loads(GTFS_IMPACTO.read_text(encoding="utf-8")).get("trechos", [])


def viagens_no_ponto(lat: float, lon: float) -> tuple[int | None, list[str]]:
    """Devolve as viagens de ônibus por dia útil (todas as linhas) no trecho do GTFS mais perto do ponto.

    Só considera trechos a até `DIST_MAX_TRECHO_M` metros. O recorte do GTFS cobre só o corredor
    da linha 867 (cofre: "Estado do código do pós-dado").

    Args:
        lat: latitude do ponto, em graus.
        lon: longitude do ponto, em graus.

    Returns:
        Tupla (viagens por dia útil, linhas do trecho). Fora do recorte: (None, []).
    """
    melhor, dist = None, DIST_MAX_TRECHO_M
    for t in _trechos_gtfs():
        d = haversine_m(lat, lon, t["lat"], t["lon"])
        if d <= dist:
            melhor, dist = t, d
    return (melhor["viagens_dia_util"], melhor["linhas"]) if melhor else (None, [])


def impacto_onibus(oc: Ocorrencia) -> dict:
    """Devolve quem sofre o problema: viagens e linhas do trecho e os ônibus que passaram.

    Junta dois dados: as viagens por dia útil e as linhas do trecho, do GTFS real da SMTR, e as
    passagens e ônibus distintos da linha do pré-dado (SIMULADO).

    Args:
        oc: ocorrência sendo julgada.

    Returns:
        Dicionário com "viagens_dia_util_gtfs" (None fora do recorte), "linhas_gtfs",
        "fonte_gtfs", "veiculos_distintos", "passagens_total" e "passagens_com_sinal".
    """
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
    """Devolve a ocorrência como o LLM a vê: campos de evidência e lugar, sem ids internos além do id da ocorrência.

    Args:
        oc: ocorrência sendo julgada.

    Returns:
        Dicionário serializável em JSON; `primeira_vez_em` vai em ISO 8601 e o motivo do pré-dado
        vai como "motivo_pre_dado".
    """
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
    """Devolve `obj` como texto JSON, sem escapar acentos, para virar a saída de uma ferramenta.

    Args:
        obj: valor a serializar; datas viram ISO 8601, objetos com `__dict__` (como `Jurisdicao`)
            viram dicionário e o resto vira `str`.

    Returns:
        O texto JSON.
    """
    def conv(o):
        """Converte o que o `json` não serializa sozinho: data, objeto com `__dict__` ou texto."""
        if isinstance(o, (date, datetime)):
            return o.isoformat()
        if hasattr(o, "__dict__"):
            return o.__dict__
        return str(o)
    return json.dumps(obj, ensure_ascii=False, default=conv)


def _tool(name: str, description: str, properties: dict | None = None, required: list[str] | None = None) -> dict:
    """Devolve o esquema de uma ferramenta no formato de função da OpenAI, sem propriedades extras.

    Args:
        name: nome da ferramenta que o LLM chama.
        description: texto que o LLM lê para saber quando usar a ferramenta.
        properties: esquema JSON de cada argumento; sem argumentos, objeto vazio.
        required: nomes dos argumentos obrigatórios.

    Returns:
        Dicionário {"type": "function", "function": {...}} com `additionalProperties` falso.
    """
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties or {}, "required": required or [],
                       "additionalProperties": False}}}


# Ferramentas que o LLM vê. As quatro de consulta não têm argumentos: valem para a ocorrência em
# julgamento. `decidir` encerra o laço do agente (ver agente.JulgadorPosDado._com_llm).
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
