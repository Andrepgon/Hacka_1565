"""Formatos de dado do pré-dado, em Pydantic. Os nomes dos campos seguem as tabelas do contrato.

`Ocorrencia` espelha a tabela `ocorrencias` como a nota do contrato a define.
`Captura` e `EventoSinal` espelham as tabelas de evidência, com nomes em português no padrão
do Data Lake da Prefeitura (`id_veiculo`, `captura_datahora`, `simulado_indicador`).
Se o contrato mudar uma coluna, altere juntos este arquivo, `db/postgres.py` e `db/schema.sql`
(regra 6 do AGENTS.md).
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# Tipos de evento de sinal. `semaforo_parada_longa` está previsto no contrato, mas nenhum
# detector produz esse evento.
EventoTipo = Literal[
    "impacto_vertical", "desvio_lateral", "lentidao_anomala", "semaforo_sem_parada", "semaforo_parada_longa"
]
# Estados da ocorrência. Fluxo do contrato: nova -> persistente -> em_verificacao -> sumiu
# (ou de volta a persistente); descartada sai do fluxo e o pós-dado a ignora.
StatusOcorrencia = Literal["nova", "persistente", "em_verificacao", "sumiu", "descartada"]


# ---------- o que o ônibus envia ----------


class Amostra(BaseModel):
    """Um segundo de viagem, como o equipamento de bordo informa (picos dentro daquele segundo).

    Attributes:
        t: segundos desde o início da viagem.
        posicao_m: metros ao longo do trajeto depois de casar o GPS com a rua; carrega o erro do GPS.
        latitude: latitude em graus, correspondente a `posicao_m`.
        longitude: longitude em graus, correspondente a `posicao_m`.
        velocidade_kmh: velocidade no segundo, em km/h.
        pico_vertical_g: maior aceleração vertical no segundo, em g.
        pico_lateral_g: maior aceleração lateral no segundo, em g.
    """

    t: float  # segundos desde o início da viagem
    posicao_m: float  # posição no trajeto depois de casar o GPS com a rua (carrega o erro do GPS)
    latitude: float
    longitude: float
    velocidade_kmh: float
    pico_vertical_g: float
    pico_lateral_g: float


class Quadro(BaseModel):
    """Um quadro da câmera frontal. Não traz rótulo: o detector precisa olhar a imagem.

    Attributes:
        id_quadro: id do quadro, no formato "<id_viagem>-Q0000".
        t: segundos desde o início da viagem.
        posicao_m: metros ao longo do trajeto no momento do quadro.
        imagem: nome do arquivo dentro do banco de imagens.
    """

    id_quadro: str
    t: float
    posicao_m: float
    latitude: float
    longitude: float
    velocidade_kmh: float
    imagem: str  # nome do arquivo dentro do banco de imagens


class Viagem(BaseModel):
    """Uma viagem de um ônibus: a série de amostras de um segundo e os quadros da câmera.

    Attributes:
        id_viagem: id da viagem, no formato "<id_veiculo>-AAAAMMDDHHMM" no simulador.
        id_veiculo: id do ônibus ("SIM-001" e seguintes no simulador).
        id_linha: código da linha, por exemplo "867".
        inicio: data e hora em que a viagem começou; `Amostra.t` conta a partir daqui.
        amostras: uma amostra por segundo, em ordem.
        quadros: quadros da câmera, em ordem.
        simulado: True quando a viagem veio do simulador.
    """

    id_viagem: str
    id_veiculo: str
    id_linha: str
    inicio: datetime
    amostras: list[Amostra]
    quadros: list[Quadro]
    simulado: bool = True


# ---------- tabelas de evidência ----------


class EventoSinal(BaseModel):
    """Uma linha da tabela `eventos_sinal`: um trecho da série que fugiu do normal do trecho.

    Attributes:
        id_evento: "EVS-<id_viagem>-000" para eventos de uma viagem e "EVS-AAAAMMDD-SEM00" para o
            evento diário de semáforo.
        id_viagem: viagem que gerou o evento. No evento diário de semáforo vale "dia", porque o
            evento junta todas as passagens do dia.
        id_veiculo: ônibus que gerou o evento. No evento diário de semáforo vale "varios"; a lista
            de ônibus fica em `janela_serie`.
        evento_datahora: momento da amostra do evento.
        posicao_m: metros ao longo do trajeto; no semáforo, a posição do semáforo.
        velocidade_kmh: velocidade na amostra do evento, em km/h.
        evento_tipo: o que fugiu do normal (ver `EventoTipo`).
        intensidade_valor: pico em g (impacto vertical e desvio lateral), razão entre a velocidade e
            a mediana do trecho (lentidão) ou número de passagens do dia (semáforo).
        janela_serie: amostras em volta do evento, como dicionários. No semáforo, um único
            dicionário com passagens, paradas, taxa de parada normal e ônibus.
        simulado_indicador: True quando o evento veio de viagem simulada.
    """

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
    intensidade_valor: float | None = None  # g (impacto, desvio), razão de velocidade (lentidão) ou passagens (semáforo)
    janela_serie: list[dict] = Field(default_factory=list)  # o trecho da série em volta do evento
    simulado_indicador: bool = True


class Deteccao(BaseModel):
    """Um achado do detector de visão num quadro, já dentro da lista fechada de subtipos.

    Attributes:
        id_subtipo: id do subtipo no catálogo.
        rotulo: rótulo de `catalogo.ROTULOS`.
        confianca_proporcao: confiança do detector, de 0 a 1.
        modelo_nome: nome do detector que achou, por exemplo "simulado-v1" ou "modelo:router".
    """

    id_subtipo: int
    rotulo: str
    confianca_proporcao: float = Field(ge=0, le=1)
    modelo_nome: str


class Captura(BaseModel):
    """Uma linha da tabela `capturas`: um quadro que o agente de percepção mandou analisar.

    Attributes:
        id_captura: "CAP-<id_quadro>".
        captura_datahora: momento do quadro.
        posicao_m: metros ao longo do trajeto no momento do quadro.
        camera_tipo: câmera de onde veio o quadro; hoje sempre "frontal".
        imagem_url: endereço da imagem servida pela API do pré-dado.
        imagem_credito: crédito da imagem no banco (por exemplo, "gerada por IA"); None quando não há.
        deteccoes: o que o detector de visão achou no quadro; vazia quando não achou nada.
        motivo_analise: por que o agente olhou este quadro.
        simulado_indicador: True quando o quadro veio de viagem simulada.
    """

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
    motivo_analise: str = ""  # por que o agente olhou este quadro
    simulado_indicador: bool = True


# ---------- a linha que o pós-dado lê ----------


class Ocorrencia(BaseModel):
    """Uma linha da tabela `ocorrencias`: um problema da rua num lugar, com as passagens que o viram.

    O agente de percepção cria e atualiza a linha. O pós-dado escreve `chamado_id`,
    `protocolo_1746` e `status = em_verificacao`; a tela "Na rua" pode pôr `status = descartada`.

    Attributes:
        id: id estável: o mesmo buraco mantém o mesmo id de um dia para o outro.
        status: estado no fluxo do contrato (ver `StatusOcorrencia`).
        subtipo_id: id do subtipo no catálogo.
        subtipo: nome do serviço no catálogo de subtipos.
        categoria: categoria do catálogo de subtipos.
        orgao_sugerido: órgão da coluna `orgao` de `subtipos_catalogo.csv`. O órgão do chamado é
            decidido no pós-dado por `app.protocolos` e pode ser outro.
        chamado_id: id do chamado; escrito pelo pós-dado.
        protocolo_1746: protocolo do chamado no 1746 SIMULADO; escrito pelo pós-dado.
        lat: latitude do centro do grupo, em graus.
        lon: longitude do centro do grupo, em graus.
        raio_m: raio de agrupamento do subtipo, em metros (`catalogo.raio_m`).
        logradouro: rua do ponto, quando há geocodificador; None sem ele.
        bairro: bairro do ponto, quando há geocodificador; None sem ele.
        ap: coluna `ap` do contrato; o pré-dado não preenche este campo.
        passagens_total: passagens de ônibus pelo ponto (nunca menos que `passagens_com_sinal`).
        passagens_com_sinal: passagens com sinal da câmera ou do acelerômetro.
        passagens_com_accel: passagens com evento de sinal.
        passagens_com_camera: passagens com detecção da câmera.
        passagens_sem_sinal_desde_reparo: passagens sem sinal desde que a linha entrou em
            `em_verificacao`; com 5 ou mais (padrão da política do agente), a linha vira `sumiu`.
        veiculos_distintos: ônibus distintos que deram sinal.
        linhas_distintas: linhas de ônibus distintas que deram sinal.
        velocidade_media_kmh: velocidade média nas observações, em km/h. Abaixo de 15 km/h um pico
            vertical é frenagem ou lombada, não buraco.
        confianca_visao: confiança média das detecções da câmera, de 0 a 1; None sem câmera.
        intensidade_sinal_g: mediana dos picos em g (impacto vertical; desvio lateral quando não há
            impacto); None sem esses eventos.
        score: nota de 0 a 1 pela fórmula do contrato.
        motivo: explicação em português do porquê da linha; a tela "Na rua" acrescenta a revisão humana.
        evidencias: dicionário com "capturas" e "eventos" (ids), "veiculos" e "linhas"; depois de uma
            revisão humana, também "revisoes_humanas".
        imagem_principal_url: imagem da detecção de maior confiança; None sem câmera.
        primeira_vez_em: primeira observação do problema.
        ultima_vez_em: última observação do problema.
        ultima_passagem_em: início da viagem mais recente que passou pelo ponto, com ou sem sinal.
        simulado: True quando a linha veio do simulador.
        versao_pipeline: versão do agente de percepção que escreveu a linha.
    """

    id: str  # estável: o mesmo buraco mantém o mesmo id de um dia para o outro
    status: StatusOcorrencia = "nova"
    subtipo_id: int
    subtipo: str
    categoria: str
    orgao_sugerido: str
    chamado_id: str | None = None  # escrito pelo pós-dado
    protocolo_1746: str | None = None  # escrito pelo pós-dado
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
    evidencias: dict = Field(default_factory=dict)  # {"capturas", "eventos", "veiculos", "linhas"} e, se revisada, "revisoes_humanas"
    imagem_principal_url: str | None = None
    primeira_vez_em: datetime
    ultima_vez_em: datetime
    ultima_passagem_em: datetime | None = None
    simulado: bool = False
    versao_pipeline: str


class Decisao(BaseModel):
    """Uma linha do log do agente de percepção: o que ele fez e por quê.

    Não confundir com `app.pos_dado.models.Decisao`, que é a decisão de julgamento sobre um chamado.

    Attributes:
        etapa: fase do dia em que a linha foi escrita, por exemplo "sinal", "visao" ou "ocorrencia".
        mensagem: texto em português do que o agente fez.
        refs: ids citados (eventos, capturas, ocorrências).
    """

    etapa: str
    mensagem: str
    refs: list[str] = Field(default_factory=list)
