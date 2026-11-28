"""Perception agent: turns a day of trips into `ocorrencias` rows.

It decides, in code and with a reason for every step:
- which frames are worth looking at (a sparse sweep, then the frames around each signal
  event, then the same stretch seen from other buses to confirm);
- what is the same problem (same subtype within the grouping radius);
- what is noise (one pass, a speed bump, slowness nobody could explain);
- the score of each occurrence, with the formula of the contract.

No LLM call is made here. The vision detector may be a model, behind its own interface.
The pos-dado reads the rows and judges them.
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
FOLGA_GPS_M = 10.0  # extra tolerance when matching a signal to what the camera saw
IMAGEM_URL = "/api/pre-dado/imagens/{arquivo}"

Geocodificador = Callable[[float, float], Awaitable[dict | None]]


@dataclass(frozen=True)
class Politica:
    varredura_viagens: int = 2  # trips swept by the camera detector
    varredura_passo_m: float = 40.0  # one frame every 40 m in the sweep
    confirmar_em_viagens: int = 3  # ask the same stretch from this many other buses
    confianca_minima: float = 0.5  # weaker detections are ignored
    confianca_forte: float = 0.7
    quadros_fortes_min: int = 2
    passagens_min: int = 3
    passagens_min_sem_confirmacao: int = 4  # the camera looked and saw nothing: ask for more passes
    veiculos_min: int = 2
    quadros_por_evento: int = 2
    olhares_por_ponto: int = 4  # a spot already seen this many times today needs no more frames
    alcance_camera_m: float = 30.0  # the camera sees the problem this far before reaching it
    max_quadros: int = 600  # ceiling of vision calls in a day
    concorrencia: int = 8
    passagens_persistente: int = 5
    passagens_sumiu: int = 5
    max_evidencias: int = 60


@dataclass
class Observacao:
    """One piece of evidence, from the camera or from the signal, placed on the map."""

    fonte: str  # "camera" | "acelerometro"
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
    id_subtipo: int
    obs: list[Observacao] = field(default_factory=list)

    @property
    def lat(self) -> float:
        return sum(o.lat for o in self.obs) / len(self.obs)

    @property
    def lon(self) -> float:
        return sum(o.lon for o in self.obs) / len(self.obs)


class ResumoDia(BaseModel):
    data_referencia: date
    viagens: int
    eventos_sinal: int
    quadros_analisados: int
    detector_visao: str
    ocorrencias: list[Ocorrencia] = Field(default_factory=list)  # written or updated today
    sem_sinal_hoje: list[str] = Field(default_factory=list)  # known occurrences nobody sensed today
    descartados: list[dict] = Field(default_factory=list)
    lombadas_aprendidas_m: list[float] = Field(default_factory=list)
    decisoes: list[Decisao] = Field(default_factory=list)


def calcular_score(com_sinal: int, total: int, veiculos: int, linhas: int, confianca_visao: float | None) -> float:
    """Formula of the contract, with visible weights."""
    score = (
        0.35 * (com_sinal / total if total else 0.0)
        + 0.25 * min(veiculos / 5, 1.0)
        + 0.15 * min(linhas / 3, 1.0)
        + 0.25 * (confianca_visao or 0.0)
    )
    return round(min(score, 1.0), 3)


class AgentePercepcao:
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
        pol = self.politica
        decisoes: list[Decisao] = []

        def registrar(etapa: str, mensagem: str, *refs: str) -> None:
            decisoes.append(Decisao(etapa=etapa, mensagem=mensagem, refs=list(refs)))

        # 1. Signal: what departs from the normal of each stretch.
        eventos: list[EventoSinal] = []
        for viagem in viagens:
            eventos += detectar_eventos(viagem, normal, lombadas_conhecidas_m=lombadas_conhecidas_m,
                                        semaforos_m=semaforos_m, lim=self.limiares)
        dia_dt = datetime.combine(dia, datetime.min.time())
        eventos += detectar_semaforos(viagens, normal, semaforos_m=semaforos_m, dia=dia_dt, lim=self.limiares)
        registrar("sinal", f"{len(eventos)} eventos de sinal em {len(viagens)} viagens")

        # 2. Vision: decide which frames to look at.
        capturas: dict[str, Captura] = {}
        lombadas_vistas: list[tuple[float, float, float]] = []  # lat, lon, posicao_m
        limite_avisado = False
        trava = asyncio.Semaphore(pol.concorrencia)

        async def analisar(viagem: Viagem, quadro: Quadro, motivo: str) -> Captura | None:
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
            capturas[quadro.id_quadro] = captura  # reserved before the call: no frame is analysed twice
            async with trava:
                achados = await self.detector.detectar(quadro.imagem, chave=quadro.id_quadro)
            for achado in achados:
                if achado.rotulo == ROTULO_LOMBADA:
                    if achado.confianca >= pol.confianca_minima:
                        lombadas_vistas.append((quadro.latitude, quadro.longitude, quadro.posicao_m))
                elif achado.rotulo in ROTULOS:  # anything outside the closed list is dropped
                    captura.deteccoes.append(Deteccao(
                        id_subtipo=ROTULOS[achado.rotulo], rotulo=achado.rotulo,
                        confianca_proporcao=achado.confianca, modelo_nome=self.detector.nome,
                    ))
            return captura

        def olhares(posicao_m: float) -> int:
            return sum(1 for c in capturas.values() if abs(c.posicao_m - posicao_m) <= 20)

        # 2a. Sparse sweep of the first trip(s).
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

        # 2b. Frames around each signal event ("the accelerometer felt something: show me").
        por_id = {v.id_viagem: v for v in viagens}
        pedidos: list[tuple[Viagem, Quadro, str]] = []
        ja_pedidos: dict[int, int] = {}
        for ev in eventos:
            ponto = int(ev.posicao_m // 40)
            if olhares(ev.posicao_m - 12) + ja_pedidos.get(ponto, 0) >= pol.olhares_por_ponto:
                continue  # this spot was already looked at enough today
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

        # 2c. Confirmation: the same stretch seen from other buses.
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

        # 3. Speed bumps the camera recognised: impacts there are not potholes.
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

        # 4. Group: the camera's detections first, then attach the signal to them.
        grupos: list[Grupo] = []

        def grupo_perto(id_subtipo: int, lat: float, lon: float, folga: float = 0.0) -> Grupo | None:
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

        # 5. Filter, score and write.
        pontos = [(a.latitude, a.longitude) for v in viagens for a in v.amostras]
        margem = 0.003  # about 300 m around the streets travelled today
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

        # 6. Known occurrences nobody sensed today: count the passes (the pos-dado decides what it means).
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

    # ---------- measuring a group ----------

    def _medir(self, grupo: Grupo, viagens: list[Viagem], analisadas: list[Captura]) -> dict:
        camera = [o for o in grupo.obs if o.fonte == "camera"]
        sinal = [o for o in grupo.obs if o.fonte == "acelerometro"]
        do_dia = next((o for o in sinal if o.id_viagem == "dia"), None)  # traffic light: one event for the day
        raio = raio_m(grupo.id_subtipo)
        passagens = [v for v in viagens if _passou_perto(v, grupo.lat, grupo.lon, raio + 25)]
        viagens_camera = {o.id_viagem for o in camera}
        viagens_sinal = {o.id_viagem for o in sinal if o.id_viagem != "dia"}
        veiculos = {o.id_veiculo for o in grupo.obs if o.id_veiculo != "varios"}
        com_sinal = len(viagens_camera | viagens_sinal)
        if do_dia:  # every pass showed the behaviour (nobody stopped)
            veiculos |= set(do_dia.extra.get("veiculos", []))
            com_sinal = max(com_sinal, int(do_dia.extra.get("passagens", 0)))
            viagens_sinal = {v.id_viagem for v in passagens}
        olhadas = [c for c in analisadas
                   if haversine_m(c.latitude, c.longitude, grupo.lat, grupo.lon) <= raio + self.politica.alcance_camera_m]
        verticais = [o.intensidade for o in sinal if o.tipo_evento == "impacto_vertical" and o.intensidade is not None]
        laterais = [o.intensidade for o in sinal if o.tipo_evento == "desvio_lateral" and o.intensidade is not None]
        impactos = verticais or laterais  # one axis per median: a swerve and an impact are different measures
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

    # ---------- writing ----------

    async def _gravar(self, grupo: Grupo, m: dict, regra: str, existentes: list[Ocorrencia], dia: date) -> Ocorrencia:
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
                oc.status = "persistente"  # the signal is back (or never left): the pos-dado reopens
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
    """Groups of the same subtype whose centres fall inside the radius are one problem (a long flood)."""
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
    return any(haversine_m(a.latitude, a.longitude, lat, lon) <= raio for a in viagem.amostras)
