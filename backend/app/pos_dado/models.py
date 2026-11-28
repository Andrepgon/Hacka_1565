"""Tickets, decisions and the timeline of each ticket. Everything here is SIMULATED 1746."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

AcaoAgente = Literal["abrir_chamado", "anexar", "revisao_humana", "descartar"]
StatusChamado = Literal["aberto", "reparado", "fechado", "reaberto"]
Faixa = Literal["alta", "media", "baixa"]
ResultadoDecisao = Literal["auto", "pendente", "confirmado", "rejeitado"]
QualidadeReparo = Literal["bom", "malfeito"]


class Marco(BaseModel):
    """One line of a ticket's timeline."""

    quando: datetime
    evento: str
    detalhe: str = ""
    quem: str = "agente"


class Chamado(BaseModel):
    id: str  # CH-0001
    protocolo_1746: str  # SIM-1746-...: never a real 1746 protocol
    ocorrencia_id: str
    status: StatusChamado = "aberto"
    servico: str
    orgao: str
    origem: Literal["onibus"] = "onibus"
    lat: float
    lon: float
    logradouro: str | None = None
    bairro: str | None = None
    texto: str
    prazo_dias_uteis: int | None = None
    prazo_texto: str | None = None  # from the protocol table (e.g. '24 horas', '6 dias úteis')
    fonte_protocolo: str | None = None  # URL of the official service
    aberto_em: datetime
    prazo_em: date | None = None
    reparado_em: datetime | None = None
    fechado_em: datetime | None = None
    reaberturas: int = 0
    reparo_qualidade: QualidadeReparo | None = None  # SIMULATED: what the crew really did (last repair)
    viagens_dia_util: int | None = None  # weekday bus trips on the stretch (real SMTR GTFS)
    linhas: list[str] = Field(default_factory=list)
    linha_do_tempo: list[Marco] = Field(default_factory=list)
    simulado: bool = True


class Decisao(BaseModel):
    """What the agent (or the operator) decided about one occurrence, and why. Audit trail."""

    id: str  # DEC-0001
    quando: datetime
    ocorrencia_id: str
    chamado_id: str | None = None
    acao: AcaoAgente
    faixa: Faixa
    score: float
    motivo: str
    decisor: str  # "llm:<model>" or "regras-v1"
    ferramentas: list[str] = Field(default_factory=list)  # tools the agent called, in order
    travas: list[str] = Field(default_factory=list)  # guardrails that changed the proposal
    texto_chamado: str | None = None
    resultado: ResultadoDecisao
    quem: str = "agente"  # "agente" or "operador:<nome>"
    nota_operador: str | None = None
