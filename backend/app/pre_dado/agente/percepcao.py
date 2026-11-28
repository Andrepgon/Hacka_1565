"""Agente de percepção: transforma as viagens de um dia em linhas da tabela `ocorrencias`.

"Agente" aqui é uma política escrita em código, sem LLM (modelo de linguagem) próprio.
Ele decide, e registra o motivo de cada passo numa `Decisao`:

- quais quadros de câmera vale a pena analisar: uma varredura espaçada das primeiras
  viagens, depois os quadros em volta de cada evento de sinal e, por fim, o mesmo trecho
  visto por outros ônibus, para confirmar;
- o que é o mesmo problema: mesmo subtipo dentro do raio de agrupamento do catálogo;
- o que é ruído: uma passagem só, uma lombada reconhecida pela câmera, lentidão que a
  câmera não explicou;
- o score de cada ocorrência, pela fórmula do contrato pré → pós.

Nenhuma chamada a LLM é feita aqui. O detector de visão (`DetectorVisao`) pode ser um
modelo, atrás da própria interface. O pós-dado lê as linhas gravadas e as julga.

Também conta as passagens dos ônibus pelas ocorrências já conhecidas que ninguém sentiu
no dia; uma ocorrência `em_verificacao` vira `sumiu` depois de
`Politica.passagens_sumiu` passagens sem sinal desde o reparo.
"""

import asyncio
import statistics
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Awaitable, Callable

from pydantic import BaseModel, Field

from app.pre_dado.catalogo import COMPATIVEL, NOME_CURTO, ROTULO_POR_SUBTIPO, ROTULOS, SUBTIPO_SO_SINAL, catalogo, raio_m
from app.pre_dado.db.store import PreDadoStore
from app.pre_dado.geo import haversine_m
from app.pre_dado.models import Captura, Decisao, Deteccao, EventoSinal, Ocorrencia, Quadro, Viagem
from app.pre_dado.sinal.detector import Limiares, NormalDoTrecho, detectar_eventos, detectar_semaforos
from app.pre_dado.sim.mundo import BancoImagens
from app.pre_dado.visao.detector import ROTULO_LOMBADA, DetectorVisao

VERSAO_PIPELINE = "pre-dado-0.1.0"
# Folga, em metros, somada às distâncias ao casar um sinal ou uma detecção com um grupo
# ou com uma ocorrência já gravada.
FOLGA_GPS_M = 10.0
IMAGEM_URL = "/api/pre-dado/imagens/{arquivo}"

# Função assíncrona (lat, lon) -> {"logradouro", "bairro"} ou None; ver agente/enderecos.py.
Geocodificador = Callable[[float, float], Awaitable[dict | None]]


@dataclass(frozen=True)
class Politica:
    """Parâmetros que o agente de percepção usa para escolher quadros e aceitar grupos.

    Attributes:
        varredura_viagens: Quantas das primeiras viagens do dia passam pela varredura da câmera.
        varredura_passo_m: Na varredura, analisa um quadro a cada tantos metros da rota.
        confirmar_em_viagens: Quando um quadro tem detecção, pede o mesmo trecho a até tantas
            outras viagens.
        confianca_minima: Confiança mínima, de 0 a 1. Detecções abaixo dela ficam na captura,
            mas não pedem confirmação nem entram nos grupos; lombadas abaixo dela não contam.
        confianca_forte: Confiança, de 0 a 1, a partir da qual um quadro conta como "forte".
        quadros_fortes_min: Quadros fortes suficientes para aceitar o grupo só pela câmera.
        passagens_min: Passagens com sinal exigidas para aceitar o grupo só pelo sinal.
        passagens_min_sem_confirmacao: Passagens com sinal exigidas quando a câmera olhou pelo
            menos 2 quadros do ponto e não viu nada.
        veiculos_min: Ônibus distintos exigidos para aceitar o grupo só pelo sinal.
        quadros_por_evento: Quadros pedidos por viagem em volta de cada evento de sinal.
        olhares_por_ponto: Um ponto já analisado este número de vezes no dia não recebe mais pedidos.
        alcance_camera_m: Distância, em metros, antes do ponto em que a câmera já enquadra o problema.
        max_quadros: Teto de quadros analisados pela visão num dia; depois dele, os quadros
            pedidos não são analisados.
        concorrencia: Chamadas ao detector de visão em paralelo.
        passagens_persistente: Passagens com sinal acumuladas para `nova` virar `persistente`.
        passagens_sumiu: Passagens sem sinal desde o reparo para `em_verificacao` virar `sumiu`.
        max_evidencias: Quantos ids de captura e de evento cada lista de `evidencias` guarda
            (os mais recentes).
    """

    varredura_viagens: int = 2
    varredura_passo_m: float = 40.0
    confirmar_em_viagens: int = 3
    confianca_minima: float = 0.5
    confianca_forte: float = 0.7
    quadros_fortes_min: int = 2
    passagens_min: int = 3
    passagens_min_sem_confirmacao: int = 4
    veiculos_min: int = 2
    quadros_por_evento: int = 2
    olhares_por_ponto: int = 4
    alcance_camera_m: float = 30.0
    max_quadros: int = 600
    concorrencia: int = 8
    passagens_persistente: int = 5
    passagens_sumiu: int = 5
    max_evidencias: int = 60


@dataclass
class Observacao:
    """Uma evidência, da câmera ou do sinal, posicionada no mapa.

    Attributes:
        fonte: "camera" (detecção num quadro) ou "acelerometro" (evento de sinal).
        id_subtipo: Subtipo do catálogo; None num evento de sinal até ele entrar num grupo.
        ref: Id da origem: `id_captura` para a câmera, `id_evento` para o sinal.
        confianca: Confiança da detecção, de 0 a 1 (só câmera).
        intensidade: Intensidade do evento de sinal, em g (só sinal).
        tipo_evento: Tipo do evento de sinal (só sinal).
        extra: No evento diário de semáforo (`id_viagem == "dia"`), o primeiro item de
            `janela_serie`, com `passagens`, `veiculos` e `taxa_parada_normal`; vazio nos demais.
    """

    fonte: str
    id_subtipo: int | None
    id_viagem: str
    id_veiculo: str
    id_linha: str
    ts: datetime
    lat: float
    lon: float
    velocidade_kmh: float | None
    ref: str
    confianca: float | None = None
    intensidade: float | None = None
    tipo_evento: str | None = None
    extra: dict = field(default_factory=dict)


@dataclass
class Grupo:
    """Observações de um mesmo subtipo que o agente trata como um só problema candidato.

    Attributes:
        id_subtipo: Subtipo do catálogo comum a todas as observações.
        obs: Observações da câmera e do sinal reunidas no grupo.
    """

    id_subtipo: int
    obs: list[Observacao] = field(default_factory=list)

    @property
    def lat(self) -> float:
        """Latitude do centro do grupo: média simples das latitudes das observações."""
        return sum(o.lat for o in self.obs) / len(self.obs)

    @property
    def lon(self) -> float:
        """Longitude do centro do grupo: média simples das longitudes das observações."""
        return sum(o.lon for o in self.obs) / len(self.obs)


class ResumoDia(BaseModel):
    """Resultado de um dia processado; é o `resumo` que POST /api/pre-dado/dias devolve.

    Attributes:
        viagens: Número de viagens recebidas no dia.
        eventos_sinal: Eventos de sinal que sobraram depois de descartar os impactos em lombada.
        quadros_analisados: Quadros mandados ao detector de visão no dia.
        detector_visao: Nome do detector de visão usado.
        ocorrencias: Ocorrências criadas ou atualizadas no dia, uma por id.
        sem_sinal_hoje: Ids de ocorrências já conhecidas que tiveram passagem de ônibus no dia,
            mas nenhum sinal.
        descartados: Candidatos que não viraram ocorrência, com `ref`, `tipo`, `posicao_m` e
            `motivo`. `posicao_m` vem preenchida nos eventos descartados e é None nos grupos
            reprovados pelo filtro.
        lombadas_aprendidas_m: Posições na rota, em metros arredondados a 10, onde a câmera
            reconheceu lombada.
        decisoes: Passos do agente, em ordem, cada um com o motivo.
    """

    data_referencia: date
    viagens: int
    eventos_sinal: int
    quadros_analisados: int
    detector_visao: str
    ocorrencias: list[Ocorrencia] = Field(default_factory=list)
    sem_sinal_hoje: list[str] = Field(default_factory=list)
    descartados: list[dict] = Field(default_factory=list)
    lombadas_aprendidas_m: list[float] = Field(default_factory=list)
    decisoes: list[Decisao] = Field(default_factory=list)


def calcular_score(com_sinal: int, total: int, veiculos: int, linhas: int, confianca_visao: float | None) -> float:
    """Calcula o score de uma ocorrência pela fórmula do contrato pré → pós.

    Score = 0,35 × (passagens com sinal / passagens totais) + 0,25 × min(ônibus / 5, 1)
    + 0,15 × min(linhas / 3, 1) + 0,25 × confiança da visão. Os pesos são os do contrato e
    ficam à vista no código. Os cortes que usam o score ficam no pós-dado.

    Args:
        com_sinal: Passagens em que houve sinal (câmera ou acelerômetro).
        total: Passagens de ônibus pelo ponto; 0 zera a primeira parcela.
        veiculos: Ônibus distintos que deram sinal.
        linhas: Linhas de ônibus distintas que deram sinal.
        confianca_visao: Confiança média da câmera, de 0 a 1; None conta como 0.

    Returns:
        O score entre 0 e 1, limitado a 1 e arredondado a 3 casas.
    """
    score = (
        0.35 * (com_sinal / total if total else 0.0)
        + 0.25 * min(veiculos / 5, 1.0)
        + 0.15 * min(linhas / 3, 1.0)
        + 0.25 * (confianca_visao or 0.0)
    )
    return round(min(score, 1.0), 3)


class AgentePercepcao:
    """Processa um dia de viagens e grava as ocorrências e as evidências no store do pré-dado.

    É montado por `pipeline.rodar_dia`, uma vez por dia simulado.
    """

    def __init__(
        self,
        *,
        detector: DetectorVisao,
        store: PreDadoStore,
        banco: BancoImagens,
        politica: Politica = Politica(),
        limiares: Limiares = Limiares(),
        geocodificar: Geocodificador | None = None,
    ):
        """Guarda as dependências do agente.

        Args:
            detector: Detector de visão que analisa cada quadro escolhido.
            store: Onde ler as ocorrências existentes e gravar as novas, o histórico e as evidências.
            banco: Banco de imagens do simulador; dá o crédito de cada imagem.
            politica: Parâmetros de escolha de quadros e de aceitação dos grupos.
            limiares: Limiares dos detectores de sinal.
            geocodificar: Busca de logradouro e bairro para ocorrências novas; None grava sem endereço.
        """
        self.detector, self.store, self.banco = detector, store, banco
        self.politica, self.limiares, self.geocodificar = politica, limiares, geocodificar

    async def processar_dia(
        self,
        viagens: list[Viagem],
        *,
        dia: date,
        normal: NormalDoTrecho,
        lombadas_conhecidas_m: list[float],
        semaforos_m: list[float],
    ) -> ResumoDia:
        """Transforma as viagens de um dia em ocorrências gravadas e devolve o resumo do dia.

        Passos, na ordem:

        1. Sinal: detecta os eventos de cada viagem e os eventos diários de semáforo.
        2. Visão: analisa a varredura das primeiras viagens, os quadros em volta de cada
           evento e o mesmo trecho em outras viagens quando a câmera viu algo.
        3. Lombada: descarta os impactos verticais perto de onde a câmera reconheceu lombada.
        4. Agrupamento: primeiro as detecções da câmera, depois os eventos de sinal
           compatíveis; grupos vizinhos do mesmo subtipo são fundidos.
        5. Filtro, score e gravação de cada grupo aprovado (ver `_passa_no_filtro` e `_gravar`).
        6. Ocorrências já conhecidas, na região do dia, que não receberam sinal: registra a
           última passagem e, se estão `em_verificacao`, soma as passagens sem sinal desde o
           reparo e marca `sumiu` ao chegar em `Politica.passagens_sumiu`.

        Grava no store as ocorrências, uma linha de histórico por ocorrência tocada, todas as
        capturas analisadas e os eventos de sinal (sem os impactos descartados por lombada).

        Args:
            viagens: Viagens do dia, com amostras de GPS e sensores e quadros de câmera.
            dia: Data de referência do dia processado.
            normal: Comportamento normal de cada trecho da rota, base dos detectores de sinal.
            lombadas_conhecidas_m: Posições, em metros na rota, das lombadas já conhecidas.
            semaforos_m: Posições, em metros na rota, dos semáforos.

        Returns:
            O `ResumoDia` com contagens, ocorrências gravadas, descartes, lombadas vistas e a
            lista de decisões.
        """
        pol = self.politica
        decisoes: list[Decisao] = []

        def registrar(etapa: str, mensagem: str, *refs: str) -> None:
            """Acrescenta uma `Decisao` (etapa, mensagem e ids citados) à lista do dia."""
            decisoes.append(Decisao(etapa=etapa, mensagem=mensagem, refs=list(refs)))

        # 1. Sinal: o que foge do normal de cada trecho.
        eventos: list[EventoSinal] = []
        for viagem in viagens:
            eventos += detectar_eventos(viagem, normal, lombadas_conhecidas_m=lombadas_conhecidas_m,
                                        semaforos_m=semaforos_m, lim=self.limiares)
        dia_dt = datetime.combine(dia, datetime.min.time())
        eventos += detectar_semaforos(viagens, normal, semaforos_m=semaforos_m, dia=dia_dt, lim=self.limiares)
        registrar("sinal", f"{len(eventos)} eventos de sinal em {len(viagens)} viagens")

        # 2. Visão: decidir quais quadros analisar.
        capturas: dict[str, Captura] = {}
        lombadas_vistas: list[tuple[float, float, float]] = []  # lat, lon, posicao_m
        limite_avisado = False
        trava = asyncio.Semaphore(pol.concorrencia)

        async def analisar(viagem: Viagem, quadro: Quadro, motivo: str) -> Captura | None:
            """Manda um quadro ao detector de visão e devolve a captura com as detecções.

            Um quadro já analisado no dia devolve a mesma captura, sem nova chamada. Lombadas
            com confiança mínima vão para `lombadas_vistas`; rótulos fora da lista fechada do
            catálogo são ignorados.

            Args:
                viagem: Viagem dona do quadro.
                quadro: Quadro de câmera a analisar.
                motivo: Por que o quadro foi pedido ("varredura", "evento ...", "confirmar ...").

            Returns:
                A captura do quadro, ou None quando o teto `Politica.max_quadros` já foi atingido.
            """
            nonlocal limite_avisado
            if quadro.id_quadro in capturas:
                return capturas[quadro.id_quadro]
            if len(capturas) >= pol.max_quadros:
                if not limite_avisado:
                    limite_avisado = True
                    registrar("visao", f"teto de {pol.max_quadros} quadros por dia atingido; parei de pedir imagens")
                return None
            captura = Captura(
                id_captura=f"CAP-{quadro.id_quadro}", id_viagem=viagem.id_viagem, id_veiculo=viagem.id_veiculo,
                id_linha=viagem.id_linha, captura_datahora=viagem.inicio + timedelta(seconds=quadro.t),
                latitude=quadro.latitude, longitude=quadro.longitude, posicao_m=quadro.posicao_m,
                velocidade_kmh=quadro.velocidade_kmh, imagem_url=IMAGEM_URL.format(arquivo=quadro.imagem),
                imagem_credito=self.banco.credito_de(quadro.imagem), motivo_analise=motivo,
                simulado_indicador=viagem.simulado,
            )
            # Reservado antes da chamada: nenhum quadro é analisado duas vezes, mesmo em paralelo.
            capturas[quadro.id_quadro] = captura
            async with trava:
                achados = await self.detector.detectar(quadro.imagem, chave=quadro.id_quadro)
            for achado in achados:
                if achado.rotulo == ROTULO_LOMBADA:
                    if achado.confianca >= pol.confianca_minima:
                        lombadas_vistas.append((quadro.latitude, quadro.longitude, quadro.posicao_m))
                elif achado.rotulo in ROTULOS:  # o que está fora da lista fechada é descartado
                    captura.deteccoes.append(Deteccao(
                        id_subtipo=ROTULOS[achado.rotulo], rotulo=achado.rotulo,
                        confianca_proporcao=achado.confianca, modelo_nome=self.detector.nome,
                    ))
            return captura

        def olhares(posicao_m: float) -> int:
            """Conta as capturas do dia a até 20 m, na rota, da posição dada (em metros)."""
            return sum(1 for c in capturas.values() if abs(c.posicao_m - posicao_m) <= 20)

        # 2a. Varredura espaçada das primeiras viagens.
        varredura: list[tuple[Viagem, Quadro]] = []
        for viagem in viagens[: pol.varredura_viagens]:
            vistos: set[int] = set()
            for q in viagem.quadros:
                celula = int(q.posicao_m // pol.varredura_passo_m)
                if celula not in vistos:
                    vistos.add(celula)
                    varredura.append((viagem, q))
        await asyncio.gather(*(analisar(v, q, "varredura") for v, q in varredura))
        registrar("visao", f"varredura: {len(varredura)} quadros, um a cada {pol.varredura_passo_m:.0f} m")

        # 2b. Quadros em volta de cada evento de sinal ("o acelerômetro sentiu algo: me mostre").
        # Na vida real, equivale a pedir ao gravador do ônibus o vídeo daqueles segundos.
        # Cada evento pede quadros de 30 m antes (alcance_camera_m) a 5 m depois do ponto,
        # do mais perto ao mais longe de 12 m antes dele. Os pedidos se acumulam em células
        # fixas de 40 m. Eventos sem viagem própria (o semáforo do dia) usam as 2 últimas viagens.
        por_id = {v.id_viagem: v for v in viagens}
        pedidos: list[tuple[Viagem, Quadro, str]] = []
        ja_pedidos: dict[int, int] = {}
        for ev in eventos:
            ponto = int(ev.posicao_m // 40)
            if olhares(ev.posicao_m - 12) + ja_pedidos.get(ponto, 0) >= pol.olhares_por_ponto:
                continue  # o ponto já foi olhado o bastante hoje
            alvos = [por_id[ev.id_viagem]] if ev.id_viagem in por_id else viagens[-2:]
            for viagem in alvos:
                perto = [q for q in viagem.quadros
                         if ev.posicao_m - pol.alcance_camera_m <= q.posicao_m <= ev.posicao_m + 5]
                perto.sort(key=lambda q: abs(q.posicao_m - (ev.posicao_m - 12)))
                novos = [q for q in perto[: pol.quadros_por_evento] if q.id_quadro not in capturas]
                pedidos += [(viagem, q, f"evento {ev.evento_tipo}") for q in novos]
                ja_pedidos[ponto] = ja_pedidos.get(ponto, 0) + len(novos)
                if novos:
                    registrar("visao", f"{ev.evento_tipo} no metro {ev.posicao_m:.0f} ({viagem.id_veiculo}): "
                                       f"pedi {len(novos)} quadro(s) do trecho", ev.id_evento)
        await asyncio.gather(*(analisar(v, q, m) for v, q, m in pedidos))

        # 2c. Confirmação: o mesmo trecho visto por outros ônibus. Para cada captura com
        # detecção, pede o quadro mais próximo (até 15 m na rota) de outras viagens.
        confirmar: list[tuple[Viagem, Quadro, str]] = []
        for cap in list(capturas.values()):
            fortes = [d for d in cap.deteccoes if d.confianca_proporcao >= pol.confianca_minima]
            if not fortes:
                continue
            outras = [v for v in viagens if v.id_viagem != cap.id_viagem][: pol.confirmar_em_viagens]
            for viagem in outras:
                q = min(viagem.quadros, key=lambda x: abs(x.posicao_m - cap.posicao_m), default=None)
                if q and abs(q.posicao_m - cap.posicao_m) <= 15 and q.id_quadro not in capturas:
                    confirmar.append((viagem, q, f"confirmar {fortes[0].rotulo}"))
            if cap.motivo_analise == "varredura":
                registrar("visao", f"câmera viu {fortes[0].rotulo} no metro {cap.posicao_m:.0f} "
                                   f"({fortes[0].confianca_proporcao:.2f}): pedi o mesmo trecho de outros ônibus",
                          cap.id_captura)
        await asyncio.gather(*(analisar(v, q, m) for v, q, m in confirmar))
        analisadas = [c for c in capturas.values()]

        # 3. Lombadas que a câmera reconheceu: impacto ali não é buraco.
        lombadas_novas: list[float] = []
        if lombadas_vistas:
            antes = len(eventos)
            eventos = [
                ev for ev in eventos
                if not (ev.evento_tipo == "impacto_vertical" and any(
                    haversine_m(ev.latitude, ev.longitude, la, lo) <= pol.alcance_camera_m + FOLGA_GPS_M
                    for la, lo, _ in lombadas_vistas))
            ]
            lombadas_novas = sorted({round(pos, -1) for _, _, pos in lombadas_vistas})
            registrar("lombada", f"câmera reconheceu lombada em {len(lombadas_novas)} ponto(s); "
                                 f"{antes - len(eventos)} impacto(s) ali foram descartados")

        # 4. Agrupar: primeiro as detecções da câmera, depois o sinal junto delas.
        # Mesmo subtipo dentro do raio do catálogo forma um grupo; subtipos diferentes no
        # mesmo lugar (buraco e lixo) ficam em grupos separados.
        grupos: list[Grupo] = []

        def grupo_perto(id_subtipo: int, lat: float, lon: float, folga: float = 0.0) -> Grupo | None:
            """Devolve o grupo do subtipo mais próximo do ponto, dentro do raio do subtipo mais a folga.

            Args:
                id_subtipo: Subtipo do catálogo procurado.
                lat: Latitude do ponto.
                lon: Longitude do ponto.
                folga: Metros somados ao raio do subtipo.

            Returns:
                O grupo mais próximo, ou None se nenhum grupo do subtipo está ao alcance.
            """
            candidatos = [g for g in grupos if g.id_subtipo == id_subtipo
                          and haversine_m(lat, lon, g.lat, g.lon) <= raio_m(id_subtipo) + folga]
            return min(candidatos, key=lambda g: haversine_m(lat, lon, g.lat, g.lon), default=None)

        for cap in analisadas:
            for det in cap.deteccoes:
                if det.confianca_proporcao < pol.confianca_minima:
                    continue
                obs = Observacao("camera", det.id_subtipo, cap.id_viagem, cap.id_veiculo, cap.id_linha,
                                 cap.captura_datahora, cap.latitude, cap.longitude, cap.velocidade_kmh,
                                 cap.id_captura, confianca=det.confianca_proporcao)
                grupo = grupo_perto(det.id_subtipo, cap.latitude, cap.longitude, FOLGA_GPS_M)
                if grupo is None:
                    grupo = Grupo(det.id_subtipo)
                    grupos.append(grupo)
                grupo.obs.append(obs)

        descartados: list[dict] = []
        for ev in eventos:
            obs = Observacao("acelerometro", None, ev.id_viagem, ev.id_veiculo, ev.id_linha, ev.evento_datahora,
                             ev.latitude, ev.longitude, ev.velocidade_kmh, ev.id_evento,
                             intensidade=ev.intensidade_valor, tipo_evento=ev.evento_tipo,
                             extra=ev.janela_serie[0] if ev.id_viagem == "dia" and ev.janela_serie else {})
            compativeis = [g for g in grupos if g.id_subtipo in COMPATIVEL[ev.evento_tipo]
                           and haversine_m(ev.latitude, ev.longitude, g.lat, g.lon)
                           <= raio_m(g.id_subtipo) + pol.alcance_camera_m + FOLGA_GPS_M]
            if compativeis:
                grupo = min(compativeis, key=lambda g: haversine_m(ev.latitude, ev.longitude, g.lat, g.lon))
                obs.id_subtipo = grupo.id_subtipo
                grupo.obs.append(obs)
                continue
            suposto = SUBTIPO_SO_SINAL[ev.evento_tipo]
            if suposto is None:
                descartados.append({"ref": ev.id_evento, "tipo": ev.evento_tipo, "posicao_m": ev.posicao_m,
                                    "motivo": "sinal sem confirmação da câmera: pode ser trânsito ou manobra"})
                continue
            obs.id_subtipo = suposto
            grupo = grupo_perto(suposto, ev.latitude, ev.longitude, FOLGA_GPS_M)
            if grupo is None:
                grupo = Grupo(suposto)
                grupos.append(grupo)
            grupo.obs.append(obs)

        grupos = _fundir_vizinhos(grupos)

        # 5. Filtrar, calcular o score e gravar.
        pontos = [(a.latitude, a.longitude) for v in viagens for a in v.amostras]
        margem = 0.003  # graus, cerca de 300 m em volta das ruas percorridas hoje
        caixa = (min(p[0] for p in pontos) - margem, min(p[1] for p in pontos) - margem,
                 max(p[0] for p in pontos) + margem, max(p[1] for p in pontos) + margem) if pontos else None
        existentes = await self.store.listar_ocorrencias(caixa)
        escritas: list[Ocorrencia] = []
        tocadas: set[str] = set()
        for grupo in grupos:
            medidas = self._medir(grupo, viagens, analisadas)
            aprovado, regra = self._passa_no_filtro(medidas)
            if not aprovado:
                descartados.append({"ref": grupo.obs[0].ref, "tipo": ROTULO_POR_SUBTIPO[grupo.id_subtipo],
                                    "posicao_m": None, "motivo": regra})
                continue
            oc = await self._gravar(grupo, medidas, regra, existentes, dia)
            escritas = [o for o in escritas if o.id != oc.id] + [oc]
            tocadas.add(oc.id)
            registrar("ocorrencia", f"{oc.id} ({oc.status}): {oc.subtipo} — {oc.motivo}", oc.id)

        # 6. Ocorrências conhecidas que ninguém sentiu hoje: contar as passagens (o pós-dado
        # decide o que isso significa). Uma viagem conta como passagem quando alguma amostra
        # fica a até raio_m + 25 m do centro. Só `em_verificacao` soma passagens sem sinal;
        # `passagens_total` destas ocorrências não muda.
        sem_sinal: list[str] = []
        for oc in existentes:
            if oc.id in tocadas or oc.status == "descartada":
                continue
            passagens = [v for v in viagens if _passou_perto(v, oc.lat, oc.lon, oc.raio_m + 25)]
            if not passagens:
                continue
            oc.ultima_passagem_em = max(v.inicio for v in passagens)
            if oc.status == "em_verificacao":
                oc.passagens_sem_sinal_desde_reparo += len(passagens)
                if oc.passagens_sem_sinal_desde_reparo >= pol.passagens_sumiu:
                    oc.status = "sumiu"
                    registrar("ocorrencia", f"{oc.id}: {oc.passagens_sem_sinal_desde_reparo} passagens sem sinal "
                                            "desde o reparo; marcada como sumiu", oc.id)
            await self.store.salvar_ocorrencia(oc)
            await self.store.salvar_historico(oc, dia)
            sem_sinal.append(oc.id)

        await self.store.salvar_capturas(analisadas)
        await self.store.salvar_eventos(eventos)
        registrar("fim", f"{len(escritas)} ocorrência(s) gravada(s), {len(descartados)} candidato(s) descartado(s), "
                         f"{len(analisadas)} quadro(s) analisado(s) por {self.detector.nome}")
        return ResumoDia(
            data_referencia=dia, viagens=len(viagens), eventos_sinal=len(eventos),
            quadros_analisados=len(analisadas), detector_visao=self.detector.nome, ocorrencias=escritas,
            sem_sinal_hoje=sem_sinal, descartados=descartados, lombadas_aprendidas_m=lombadas_novas,
            decisoes=decisoes,
        )

    # ---------- medir um grupo ----------

    def _medir(self, grupo: Grupo, viagens: list[Viagem], analisadas: list[Captura]) -> dict:
        """Mede um grupo no dia: passagens, ônibus, linhas, câmera e sinal.

        Uma viagem conta como passagem quando alguma amostra fica a até o raio do subtipo
        mais 25 m do centro do grupo. Quando o grupo tem o evento diário de semáforo
        (`id_viagem == "dia"`), as passagens e os ônibus desse evento entram na contagem e
        todas as viagens que passaram pelo ponto contam como passagens com acelerômetro.

        Args:
            grupo: Grupo a medir.
            viagens: Viagens do dia.
            analisadas: Capturas analisadas no dia.

        Returns:
            Dicionário com as chaves `total`, `com_sinal`, `com_accel`, `com_camera`
            (passagens), `veiculos` e `linhas` (conjuntos de ids), `confianca_visao` (média,
            ou None sem câmera), `quadros_fortes`, `quadros_com_deteccao`, `quadros_olhados`
            (capturas a até raio + alcance da câmera), `intensidade` (mediana em g dos
            impactos verticais, ou dos desvios laterais se não houver impacto; None sem
            nenhum), `velocidade` (média em km/h, ou None), `tipos_evento`, `desvios`,
            `do_dia` (o `extra` do evento de semáforo, ou None), `capturas` e `eventos`
            (ids), `melhor_imagem` (URL do quadro de maior confiança, ou None), `primeira`
            e `ultima` (datas das observações) e `ultima_passagem` (início da última
            passagem, ou None).
        """
        camera = [o for o in grupo.obs if o.fonte == "camera"]
        sinal = [o for o in grupo.obs if o.fonte == "acelerometro"]
        do_dia = next((o for o in sinal if o.id_viagem == "dia"), None)  # semáforo: um evento por dia
        raio = raio_m(grupo.id_subtipo)
        passagens = [v for v in viagens if _passou_perto(v, grupo.lat, grupo.lon, raio + 25)]
        viagens_camera = {o.id_viagem for o in camera}
        viagens_sinal = {o.id_viagem for o in sinal if o.id_viagem != "dia"}
        veiculos = {o.id_veiculo for o in grupo.obs if o.id_veiculo != "varios"}
        com_sinal = len(viagens_camera | viagens_sinal)
        if do_dia:  # toda passagem mostrou o comportamento (ninguém parou)
            veiculos |= set(do_dia.extra.get("veiculos", []))
            com_sinal = max(com_sinal, int(do_dia.extra.get("passagens", 0)))
            viagens_sinal = {v.id_viagem for v in passagens}
        olhadas = [c for c in analisadas
                   if haversine_m(c.latitude, c.longitude, grupo.lat, grupo.lon) <= raio + self.politica.alcance_camera_m]
        verticais = [o.intensidade for o in sinal if o.tipo_evento == "impacto_vertical" and o.intensidade is not None]
        laterais = [o.intensidade for o in sinal if o.tipo_evento == "desvio_lateral" and o.intensidade is not None]
        impactos = verticais or laterais  # um eixo por mediana: desvio e impacto são medidas diferentes
        velocidades = [o.velocidade_kmh for o in grupo.obs if o.velocidade_kmh is not None]
        return {
            "total": max(len(passagens), com_sinal),
            "com_sinal": com_sinal,
            "com_accel": len(viagens_sinal),
            "com_camera": len(viagens_camera),
            "veiculos": veiculos,
            "linhas": {o.id_linha for o in grupo.obs},
            "confianca_visao": round(sum(o.confianca for o in camera) / len(camera), 2) if camera else None,
            "quadros_fortes": sum(1 for o in camera if o.confianca >= self.politica.confianca_forte),
            "quadros_com_deteccao": len(camera),
            "quadros_olhados": len(olhadas),
            "intensidade": round(statistics.median(impactos), 2) if impactos else None,
            "velocidade": round(sum(velocidades) / len(velocidades), 1) if velocidades else None,
            "tipos_evento": sorted({o.tipo_evento for o in sinal if o.tipo_evento}),
            "desvios": len({o.id_viagem for o in sinal if o.tipo_evento == "desvio_lateral"}),
            "do_dia": do_dia.extra if do_dia else None,
            "capturas": [o.ref for o in camera],
            "eventos": [o.ref for o in sinal],
            "melhor_imagem": next((c.imagem_url for c in analisadas
                                   if c.id_captura == max(camera, key=lambda o: o.confianca).ref), None) if camera else None,
            "ultima": max(o.ts for o in grupo.obs),
            "primeira": min(o.ts for o in grupo.obs),
            "ultima_passagem": max((v.inicio for v in passagens), default=None),
        }

    def _passa_no_filtro(self, m: dict) -> tuple[bool, str]:
        """Decide se um grupo medido vira ocorrência e devolve a regra que decidiu.

        Aceita pelo primeiro caminho que valer, nesta ordem:

        1. Sinal e câmera concordam: pelo menos 1 passagem com acelerômetro e a câmera
           "firme" (1 quadro com confiança >= `confianca_forte` ou 2 quadros com detecção).
        2. Só câmera: pelo menos `quadros_fortes_min` quadros com confiança >= `confianca_forte`.
        3. Só sinal: pelo menos `passagens_min` passagens com sinal de `veiculos_min` ônibus
           distintos. Quando a câmera olhou 2 ou mais quadros do ponto e não detectou nada,
           o mínimo de passagens passa a `passagens_min_sem_confirmacao`.

        Args:
            m: Medidas do grupo, como devolvidas por `_medir`.

        Returns:
            Tupla (aprovado, regra): `aprovado` diz se o grupo passa; `regra` é o texto da
            regra que aprovou ou, na reprovação, a descrição da evidência fraca.
        """
        pol = self.politica
        camera_firme = m["quadros_fortes"] >= 1 or m["quadros_com_deteccao"] >= 2
        if m["com_accel"] >= 1 and camera_firme:
            return True, "sinal e câmera concordam no mesmo ponto"
        if m["quadros_fortes"] >= pol.quadros_fortes_min:
            return True, f"câmera com confiança ≥ {pol.confianca_forte} em {m['quadros_fortes']} quadros"
        sem_confirmacao = m["quadros_com_deteccao"] == 0 and m["quadros_olhados"] >= 2
        minimo = pol.passagens_min_sem_confirmacao if sem_confirmacao else pol.passagens_min
        if m["com_sinal"] >= minimo and len(m["veiculos"]) >= pol.veiculos_min:
            return True, f"{m['com_sinal']} passagens com sinal de {len(m['veiculos'])} ônibus"
        return False, (f"evidência fraca: {m['com_sinal']} passagem(ns), {len(m['veiculos'])} ônibus, "
                       f"{m['quadros_fortes']} quadro(s) forte(s)")

    def _motivo(self, id_subtipo: int, m: dict, regra: str) -> str:
        """Escreve, em português, o motivo da ocorrência que vai para a coluna `motivo`.

        Junta as passagens com sinal (ou, no semáforo, as passagens sem parada e a taxa
        normal de parada), o pico mediano em g, desvios, lentidão e o que a câmera viu.

        Args:
            id_subtipo: Subtipo do grupo, para o nome curto do problema.
            m: Medidas do grupo, como devolvidas por `_medir`.
            regra: Regra do filtro que aprovou o grupo.

        Returns:
            As partes separadas por "; ", terminadas por ". Regra: <regra>.".
        """
        partes = [f"{m['com_sinal']} de {m['total']} passagens com sinal"]
        if m["do_dia"]:
            partes = [f"nenhuma parada em {m['do_dia'].get('passagens')} passagens; "
                      f"o normal é parar em {m['do_dia'].get('taxa_parada_normal', 0):.0%} delas"]
        if m["intensidade"] is not None:
            eixo = "vertical" if "impacto_vertical" in m["tipos_evento"] else "lateral"
            partes.append(f"pico {eixo} mediano de {m['intensidade']:.2f} g")
            if eixo == "vertical" and m["desvios"]:
                partes.append(f"ônibus desviou em {m['desvios']} passagem(ns)")
        if "lentidao_anomala" in m["tipos_evento"]:
            partes.append("ônibus muito abaixo da velocidade normal do trecho")
        rotulo = NOME_CURTO[ROTULO_POR_SUBTIPO[id_subtipo]]
        if m["quadros_com_deteccao"]:
            partes.append(f"câmera viu {rotulo} em {m['quadros_com_deteccao']} quadro(s) "
                          f"(confiança média {m['confianca_visao']:.2f})")
        elif m["quadros_olhados"]:
            partes.append(f"câmera olhou {m['quadros_olhados']} quadro(s) do ponto e não confirmou")
        else:
            partes.append("sem imagem do ponto")
        return "; ".join(partes) + f". Regra: {regra}."

    # ---------- gravar ----------

    async def _gravar(self, grupo: Grupo, m: dict, regra: str, existentes: list[Ocorrencia], dia: date) -> Ocorrencia:
        """Cria ou atualiza a ocorrência do grupo, grava a linha e a foto do dia no histórico.

        Procura em `existentes` uma ocorrência do mesmo subtipo, não `descartada`, a até o
        maior dos dois raios mais `FOLGA_GPS_M`. O id é estável: o mesmo problema mantém o
        mesmo id entre os dias, e `ocorrencias_historico` guarda uma linha por dia.

        Na atualização:

        - soma as passagens do dia aos contadores e une ônibus e linhas;
        - `confianca_visao`, `intensidade_sinal_g` e `velocidade_media_kmh` passam a ser os
          valores medidos só no dia, quando o dia tem valor; senão ficam os anteriores;
        - `evidencias` é remontado só com `capturas`, `eventos` (os últimos
          `max_evidencias` de cada), `veiculos` e `linhas`; outras chaves que a linha tinha
          (como `revisoes_humanas`, gravada pela revisão humana) não são copiadas;
        - `em_verificacao` ou `sumiu` voltam a `persistente`, com o mesmo id, e zeram
          `passagens_sem_sinal_desde_reparo`;
        - `nova` vira `persistente` quando a primeira vez foi em outro dia e as passagens com
          sinal acumuladas chegam a `Politica.passagens_persistente`.

        Na criação: status `nova`, id de `store.proximo_id()`, `orgao_sugerido` vindo da
        coluna `orgao` do catálogo de subtipos, e não de `app.protocolos` (o pós-dado busca o
        órgão em `app.protocolos` e só usa este valor quando o subtipo não tem protocolo na
        tabela), `simulado=True` e endereço do geocodificador, quando houver. A
        nova ocorrência é acrescentada a `existentes`, para os grupos seguintes do dia.

        Em ambos os casos recalcula ônibus e linhas distintos, imagem principal, última
        passagem, score e motivo.

        Args:
            grupo: Grupo aprovado pelo filtro.
            m: Medidas do grupo, como devolvidas por `_medir`.
            regra: Regra do filtro que aprovou o grupo.
            existentes: Ocorrências já conhecidas na região do dia; é alterada no lugar.
            dia: Data de referência do dia.

        Returns:
            A ocorrência como foi gravada.
        """
        pol = self.politica
        sub = catalogo()[grupo.id_subtipo]
        raio = raio_m(grupo.id_subtipo)
        igual = [o for o in existentes if o.subtipo_id == grupo.id_subtipo and o.status != "descartada"
                 and haversine_m(o.lat, o.lon, grupo.lat, grupo.lon) <= max(raio, o.raio_m) + FOLGA_GPS_M]

        if igual:
            oc = min(igual, key=lambda o: haversine_m(o.lat, o.lon, grupo.lat, grupo.lon))
            ev = oc.evidencias
            veiculos = set(ev.get("veiculos", [])) | m["veiculos"]
            linhas = set(ev.get("linhas", [])) | m["linhas"]
            oc.passagens_total += m["total"]
            oc.passagens_com_sinal += m["com_sinal"]
            oc.passagens_com_accel += m["com_accel"]
            oc.passagens_com_camera += m["com_camera"]
            oc.confianca_visao = m["confianca_visao"] if m["confianca_visao"] is not None else oc.confianca_visao
            oc.intensidade_sinal_g = m["intensidade"] if m["intensidade"] is not None else oc.intensidade_sinal_g
            oc.velocidade_media_kmh = m["velocidade"] or oc.velocidade_media_kmh
            oc.evidencias = {
                "capturas": (ev.get("capturas", []) + m["capturas"])[-pol.max_evidencias:],
                "eventos": (ev.get("eventos", []) + m["eventos"])[-pol.max_evidencias:],
                "veiculos": sorted(veiculos), "linhas": sorted(linhas),
            }
            visto_em_outro_dia = oc.primeira_vez_em.date() != dia
            if oc.status in ("em_verificacao", "sumiu"):
                oc.status = "persistente"  # o sinal voltou (ou nunca saiu): o pós-dado reabre
                oc.passagens_sem_sinal_desde_reparo = 0
            elif oc.status == "nova" and visto_em_outro_dia and oc.passagens_com_sinal >= pol.passagens_persistente:
                oc.status = "persistente"
            oc.ultima_vez_em = max(oc.ultima_vez_em, m["ultima"])
        else:
            oc = Ocorrencia(
                id=await self.store.proximo_id(), status="nova", subtipo_id=sub.id, subtipo=sub.subtipo,
                categoria=sub.categoria, orgao_sugerido=sub.orgao, lat=round(grupo.lat, 6), lon=round(grupo.lon, 6),
                raio_m=raio, passagens_total=m["total"], passagens_com_sinal=m["com_sinal"],
                passagens_com_accel=m["com_accel"], passagens_com_camera=m["com_camera"],
                confianca_visao=m["confianca_visao"], intensidade_sinal_g=m["intensidade"],
                velocidade_media_kmh=m["velocidade"], motivo="",
                evidencias={"capturas": m["capturas"][-pol.max_evidencias:], "eventos": m["eventos"][-pol.max_evidencias:],
                            "veiculos": sorted(m["veiculos"]), "linhas": sorted(m["linhas"])},
                primeira_vez_em=m["primeira"], ultima_vez_em=m["ultima"],
                simulado=True, versao_pipeline=VERSAO_PIPELINE,
            )
            if self.geocodificar:
                endereco = await self.geocodificar(oc.lat, oc.lon)
                if endereco:
                    oc.logradouro, oc.bairro = endereco.get("logradouro"), endereco.get("bairro")
            existentes.append(oc)
        oc.veiculos_distintos = len(oc.evidencias["veiculos"])
        oc.linhas_distintas = len(oc.evidencias["linhas"])
        oc.imagem_principal_url = m["melhor_imagem"] or oc.imagem_principal_url
        oc.ultima_passagem_em = m["ultima_passagem"] or oc.ultima_passagem_em
        oc.score = calcular_score(oc.passagens_com_sinal, oc.passagens_total, oc.veiculos_distintos,
                                  oc.linhas_distintas, oc.confianca_visao)
        oc.motivo = self._motivo(grupo.id_subtipo, m, regra)
        await self.store.salvar_ocorrencia(oc)
        await self.store.salvar_historico(oc, dia)
        return oc


def _fundir_vizinhos(grupos: list[Grupo]) -> list[Grupo]:
    """Funde grupos do mesmo subtipo cujos centros ficam dentro do raio e devolve a lista nova.

    Um alagamento longo, por exemplo, nasce em vários grupos e é um problema só. Percorre
    os grupos ordenados por (subtipo, lat, lon) e junta cada um ao primeiro grupo já
    fundido do mesmo subtipo a até `raio_m(subtipo) + FOLGA_GPS_M`.

    Args:
        grupos: Grupos do dia; não são alterados.

    Returns:
        Grupos novos, na ordem de (subtipo, lat, lon) do primeiro grupo de cada fusão.
    """
    fundidos: list[Grupo] = []
    for grupo in sorted(grupos, key=lambda g: (g.id_subtipo, g.lat, g.lon)):
        alvo = next((f for f in fundidos if f.id_subtipo == grupo.id_subtipo
                     and haversine_m(f.lat, f.lon, grupo.lat, grupo.lon) <= raio_m(grupo.id_subtipo) + FOLGA_GPS_M), None)
        if alvo:
            alvo.obs += grupo.obs
        else:
            fundidos.append(Grupo(grupo.id_subtipo, list(grupo.obs)))
    return fundidos


def _passou_perto(viagem: Viagem, lat: float, lon: float, raio: float) -> bool:
    """Diz se alguma amostra de GPS da viagem fica a até `raio` metros do ponto."""
    return any(haversine_m(a.latitude, a.longitude, lat, lon) <= raio for a in viagem.amostras)
