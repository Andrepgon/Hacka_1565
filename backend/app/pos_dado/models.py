"""Modelos do pós-dado: chamado, decisão e linha do tempo do chamado.

Todo chamado aqui é do 1746 SIMULADO: nada é enviado à Prefeitura.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

# O que o agente pode fazer com uma ocorrência.
AcaoAgente = Literal["abrir_chamado", "anexar", "revisao_humana", "descartar"]
StatusChamado = Literal["aberto", "reparado", "fechado", "reaberto"]
# Faixa de evidência calculada pelo código a partir do score e dos ônibus distintos.
Faixa = Literal["alta", "media", "baixa"]
# auto: aplicada sem operador; pendente: na fila do operador; confirmado/rejeitado: o operador respondeu.
ResultadoDecisao = Literal["auto", "pendente", "confirmado", "rejeitado"]
# Reparo da demonstração: "bom" tira o problema do gabarito simulado, "malfeito" deixa.
QualidadeReparo = Literal["bom", "malfeito"]


class Marco(BaseModel):
    """Uma linha da linha do tempo de um chamado.

    Attributes:
        quando: data e hora do evento (relógio real do servidor).
        evento: nome do evento, por exemplo "aberto", "evidencia_anexada", "baixa_da_equipe",
            "fechado_pelos_onibus" ou "reaberto_pelos_onibus".
        detalhe: frase para a tela explicando o evento.
        quem: autor do evento: "agente", "operador:<nome>" ou "equipe:<nome>".
    """

    quando: datetime
    evento: str
    detalhe: str = ""
    quem: str = "agente"


class Chamado(BaseModel):
    """Chamado do 1746 SIMULADO aberto a partir de uma ocorrência.

    Attributes:
        id: identificador interno no formato "CH-0001".
        protocolo_1746: protocolo no formato "SIM-1746-000001". Nunca é um protocolo real do 1746.
        ocorrencia_id: id da linha de `ocorrencias` que originou o chamado.
        status: "aberto", "reparado" (a equipe deu baixa e os ônibus ainda não confirmaram),
            "fechado" (os ônibus não viram mais o problema) ou "reaberto" (o sinal voltou).
        servico: nome oficial do serviço na tabela de protocolos (`app.protocolos`). Sem protocolo
            na tabela, guarda o nome do subtipo da ocorrência.
        orgao: órgão responsável pela tabela de protocolos, a concessionária numa via concedida
            ou, sem protocolo na tabela, o `orgao_sugerido` do pré-dado.
        origem: sempre "onibus": o chamado nasce da frota.
        texto: texto do chamado para o órgão.
        prazo_dias_uteis: prazo em dias úteis da tabela de protocolos; None em via concedida,
            sem protocolo ou quando o prazo não é em dias úteis.
        prazo_texto: prazo como está na tabela de protocolos (ex.: "24 horas", "6 dias úteis");
            "definido no contrato de concessão" em via concedida e "sem protocolo na tabela" sem protocolo.
        fonte_protocolo: URL do serviço oficial de onde veio o protocolo.
        aberto_em: data e hora de abertura (relógio real, não o dia simulado do pré-dado).
        prazo_em: data limite calculada na abertura; feriados não são descontados. None em via
            concedida, sem protocolo na tabela ou quando o protocolo não tem prazo fixo.
        reparado_em: quando a equipe deu a última baixa.
        fechado_em: quando os ônibus confirmaram que o problema sumiu.
        reaberturas: quantas vezes o chamado foi reaberto pelos ônibus.
        reparo_qualidade: SIMULADO: o que a equipe fez de fato no último reparo.
        viagens_dia_util: viagens de ônibus por dia útil no trecho, do GTFS (dados de horário do
            transporte) real da SMTR (Secretaria Municipal de Transportes). None fora do recorte.
        linhas: linhas de ônibus do mesmo trecho do GTFS.
        linha_do_tempo: eventos do chamado, em ordem de acontecimento.
        simulado: sempre True: o chamado é do 1746 SIMULADO.
    """

    id: str
    protocolo_1746: str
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
    prazo_texto: str | None = None
    fonte_protocolo: str | None = None
    aberto_em: datetime
    prazo_em: date | None = None
    reparado_em: datetime | None = None
    fechado_em: datetime | None = None
    reaberturas: int = 0
    reparo_qualidade: QualidadeReparo | None = None
    viagens_dia_util: int | None = None
    linhas: list[str] = Field(default_factory=list)
    linha_do_tempo: list[Marco] = Field(default_factory=list)
    simulado: bool = True


class Decisao(BaseModel):
    """O que o agente (ou o operador) decidiu sobre uma ocorrência, e por quê. Trilha de auditoria.

    Attributes:
        id: identificador no formato "DEC-0001".
        quando: data e hora do julgamento.
        chamado_id: chamado aberto a partir desta decisão, ou o chamado ao qual a ocorrência foi
            anexada. None enquanto nenhum chamado está ligado.
        acao: ação final, depois das travas.
        faixa: faixa de evidência calculada pelo código no momento do julgamento.
        score: score da ocorrência no momento do julgamento (0 a 1).
        motivo: explicação da proposta, escrita pelo LLM (até 600 caracteres) ou por `regras-v1`.
        decisor: "llm:<modelo>", "regras-v1" ou "regras-v1 (modelo falhou: <exceção>)".
        ferramentas: nomes das ferramentas chamadas, em ordem (com o LLM, inclui "decidir").
        travas: uma frase por trava que mudou a proposta; vazia se a proposta passou.
        texto_chamado: texto do chamado; só guardado nas ações "abrir_chamado" e "revisao_humana".
        resultado: "auto", "pendente", "confirmado" ou "rejeitado".
        quem: "agente" ou "operador:<nome>" depois que o operador responde.
        nota_operador: nota livre do operador ao confirmar ou rejeitar.
    """

    id: str
    quando: datetime
    ocorrencia_id: str
    chamado_id: str | None = None
    acao: AcaoAgente
    faixa: Faixa
    score: float
    motivo: str
    decisor: str
    ferramentas: list[str] = Field(default_factory=list)
    travas: list[str] = Field(default_factory=list)
    texto_chamado: str | None = None
    resultado: ResultadoDecisao
    quem: str = "agente"
    nota_operador: str | None = None
