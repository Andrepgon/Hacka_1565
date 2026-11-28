"""Data shapes of the pre-dado. Field names follow the contract tables.

`Ocorrencia` mirrors the `ocorrencias` table exactly as the contract note defines it today.
`Captura` and `EventoSinal` mirror the evidence tables (Data Lake naming). If the contract
renames a column, change it here and in db/postgres.py, nowhere else.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

EventoTipo = Literal[
    "impacto_vertical", "desvio_lateral", "lentidao_anomala", "semaforo_sem_parada", "semaforo_parada_longa"
]
StatusOcorrencia = Literal["nova", "persistente", "em_verificacao", "sumiu", "descartada"]


# ---------- what the bus sends ----------


class Amostra(BaseModel):
    """One second of a trip, as the on-board unit reports it (peaks within that second)."""

    t: float  # seconds since the trip started
    posicao_m: float  # position along the route after map matching (carries GPS error)
    latitude: float
    longitude: float
    velocidade_kmh: float
    pico_vertical_g: float
    pico_lateral_g: float


class Quadro(BaseModel):
    """One frame of the front camera. Holds no label: the detector must look at the image."""

    id_quadro: str
    t: float
    posicao_m: float
    latitude: float
    longitude: float
    velocidade_kmh: float
    imagem: str  # file name inside the image bank


class Viagem(BaseModel):
    id_viagem: str
    id_veiculo: str
    id_linha: str
    inicio: datetime
    amostras: list[Amostra]
    quadros: list[Quadro]
    simulado: bool = True


# ---------- evidence tables ----------


class EventoSinal(BaseModel):
    id_evento: str
    id_viagem: str
    id_veiculo: str
    id_linha: str
    evento_datahora: datetime
    latitude: float
    longitude: float
    posicao_m: float
    velocidade_kmh: float | None = None
    evento_tipo: EventoTipo
    intensidade_valor: float | None = None  # g (impact, swerve), speed ratio (slowness) or passes (traffic light)
    janela_serie: list[dict] = Field(default_factory=list)  # the stretch of the series around the event
    simulado_indicador: bool = True


class Deteccao(BaseModel):
    id_subtipo: int
    rotulo: str
    confianca_proporcao: float = Field(ge=0, le=1)
    modelo_nome: str


class Captura(BaseModel):
    id_captura: str
    id_viagem: str
    id_veiculo: str
    id_linha: str
    captura_datahora: datetime
    latitude: float
    longitude: float
    posicao_m: float
    velocidade_kmh: float | None = None
    camera_tipo: str = "frontal"
    imagem_url: str
    imagem_credito: str | None = None
    deteccoes: list[Deteccao] = Field(default_factory=list)
    motivo_analise: str = ""  # why the agent looked at this frame
    simulado_indicador: bool = True


# ---------- the row the pos-dado reads ----------


class Ocorrencia(BaseModel):
    id: str  # stable: the same pothole keeps the same id across days
    status: StatusOcorrencia = "nova"
    subtipo_id: int
    subtipo: str
    categoria: str
    orgao_sugerido: str
    chamado_id: str | None = None  # written by the pos-dado
    protocolo_1746: str | None = None  # written by the pos-dado
    lat: float
    lon: float
    raio_m: float = 15.0
    logradouro: str | None = None
    bairro: str | None = None
    ap: str | None = None
    passagens_total: int = 0
    passagens_com_sinal: int = 0
    passagens_com_accel: int = 0
    passagens_com_camera: int = 0
    passagens_sem_sinal_desde_reparo: int = 0
    veiculos_distintos: int = 0
    linhas_distintas: int = 0
    velocidade_media_kmh: float | None = None
    confianca_visao: float | None = None
    intensidade_sinal_g: float | None = None
    score: float = Field(default=0.0, ge=0, le=1)
    motivo: str
    evidencias: dict = Field(default_factory=dict)  # {"capturas": [...], "eventos": [...], "veiculos": [...], "linhas": [...]}
    imagem_principal_url: str | None = None
    primeira_vez_em: datetime
    ultima_vez_em: datetime
    ultima_passagem_em: datetime | None = None
    simulado: bool = False
    versao_pipeline: str


class Decisao(BaseModel):
    """One line of the perception agent's log: what it did and why."""

    etapa: str
    mensagem: str
    refs: list[str] = Field(default_factory=list)
