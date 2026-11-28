"""Rotas do pré-dado: simular um dia de ônibus, ler as ocorrências e as evidências delas.

    GET  /api/pre-dado/mundo                 rota, semáforos e gabarito (SIMULADO)
    PUT  /api/pre-dado/mundo                 troca o gabarito (os resultados mudam junto)
    GET  /api/pre-dado/viagem?seed=1         uma viagem: séries, quadros de câmera e eventos de sinal
    POST /api/pre-dado/dias                  simula um dia e deixa o agente de percepção gravar as linhas
    GET  /api/pre-dado/ocorrencias           as linhas que o pós-dado lê
    GET  /api/pre-dado/ocorrencias/{id}      uma linha e o histórico diário dela
    POST /api/pre-dado/ocorrencias/{id}/revisao  revisão humana da tela "Na rua": confirma ou descarta a linha
    GET  /api/pre-dado/capturas/{id}         evidência: um quadro de câmera e o que foi detectado nele
    GET  /api/pre-dado/eventos/{id}          evidência: um evento de sinal e o trecho da série dele
    GET  /api/pre-dado/imagens/{arquivo}     banco de imagens
    POST /api/pre-dado/reiniciar             apaga o que este pipeline simulou

Cada rota trabalha no estado do pré-dado da sala do visitante, ou no estado compartilhado para clientes
sem cookie (ver `app/salas.py`). Nenhuma rota pede autenticação. Também monta o estado `PreDado`
(em create_app) e inicia o armazenamento dele no boot, com queda para memória se o banco falhar.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.pre_dado.agente.enderecos import geocodificador_oficial
from app.pre_dado.agente.percepcao import ResumoDia
from app.pre_dado.db.postgres import PostgresPreDadoStore
from app.pre_dado.db.store import MemoryPreDadoStore, PreDadoStore
from app.pre_dado.geo import Rota, carregar_rota
from app.pre_dado.pipeline import Placar, normal_do_mundo, rodar_dia
from app.pre_dado.revisao import Revisao, RevisaoNaoPermitida, registrar_revisao
from app.pre_dado.sinal.detector import NormalDoTrecho, detectar_eventos
from app.pre_dado.sim.mundo import ROTA_PADRAO, BancoImagens, Mundo, carregar_banco, carregar_mundo
from app.pre_dado.sim.viagem import simular_viagem
from app.pre_dado.visao.detector import DetectorModelo, DetectorSimulado, DetectorVisao
from app.salas import pre_dado_de
from app.settings import Settings

log = logging.getLogger(__name__)
router = APIRouter(prefix="/pre-dado", tags=["pre-dado"])


@dataclass
class PreDado:
    """Tudo de que o pré-dado precisa: o compartilhado é montado uma vez por create_app() e cada sala tem o seu.

    Attributes:
        mundo: Mundo SIMULADO, com o gabarito dos problemas, semáforos e lombadas.
        rota: Traçado da linha de ônibus simulada.
        banco: Banco de imagens usado pelos quadros de câmera.
        detector: Detector de visão: o modelo multimodal da cascata ou o simulado (simulado-v1).
        store: Armazenamento das ocorrências e evidências (Postgres ou memória).
        store_fallback: Texto preenchido quando o armazenamento configurado falhou no boot; vazio se não falhou.
        normal: Normal de cada trecho aprendido com dias comuns; None até a primeira necessidade ou depois
            de trocar o mundo.
        ultimo_dia: Último dia simulado; None antes do primeiro dia e depois de reiniciar.
        lock: Trava que deixa um só dia (ou troca de mundo, ou reinício) rodar por vez.
    """

    mundo: Mundo
    rota: Rota
    banco: BancoImagens
    detector: DetectorVisao
    store: PreDadoStore
    store_fallback: str = ""
    normal: NormalDoTrecho | None = None
    ultimo_dia: date | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def normal_do_trecho(self) -> NormalDoTrecho:
        """Devolve o normal de cada trecho do mundo atual, aprendendo-o na primeira chamada (simula o histórico)."""
        if self.normal is None:
            self.normal = normal_do_mundo(self.mundo, self.rota, self.banco)
        return self.normal


def montar_pre_dado(settings: Settings, store: PreDadoStore | None = None) -> PreDado:
    """Monta o estado compartilhado do pré-dado: mundo padrão, rota padrão, banco de imagens, detector e store.

    O detector é o `DetectorModelo` (modelo multimodal da cascata, via call_model) só quando LLM_FAKE está
    desligado, há chave da OpenAI e todos os arquivos do banco de imagens existem no disco; senão é o
    `DetectorSimulado` (simulado-v1). Não inicia o armazenamento: isso é `iniciar_pre_dado`, no boot.

    Args:
        settings: Configurações do processo.
        store: Armazenamento a usar; sem valor, Postgres se houver DATABASE_URL, senão memória.

    Returns:
        O estado do pré-dado, sem normal aprendido e sem dia simulado.
    """
    banco = carregar_banco()
    imagens_prontas = bool(banco._info) and all(banco.existe(a) for a in banco._info)
    usar_modelo = not settings.llm_fake and bool(settings.openai_api_key) and imagens_prontas
    detector: DetectorVisao = DetectorModelo(banco) if usar_modelo else DetectorSimulado(banco)
    if store is None:
        store = PostgresPreDadoStore(settings.database_url) if settings.database_url else MemoryPreDadoStore()
    return PreDado(mundo=carregar_mundo(), rota=carregar_rota(ROTA_PADRAO), banco=banco, detector=detector, store=store)


async def iniciar_pre_dado(pre: PreDado) -> None:
    """Inicia o armazenamento do pré-dado no boot; se falhar, troca por memória em vez de derrubar o app.

    A queda fica registrada no log e em `pre.store_fallback`, que GET /api/pre-dado/mundo mostra no campo
    `store`.

    Args:
        pre: Estado do pré-dado, alterado no lugar.
    """
    try:
        await pre.store.init()
    except Exception as exc:
        failed = type(pre.store).__name__
        log.error("pre-dado store %s failed at boot (%s); using memory", failed, type(exc).__name__)
        pre.store, pre.store_fallback = MemoryPreDadoStore(), f"{failed} failed at boot; using memory"


def _pre(request: Request) -> PreDado:
    """Devolve o estado do pré-dado da sala do visitante, ou o compartilhado."""
    return pre_dado_de(request)


class DiaRequest(BaseModel):
    """Pedido de um dia simulado de ônibus.

    Também é o corpo de POST /api/pos-dado/dia, que repassa o pedido a `simular_um_dia`.

    Attributes:
        data: Dia a simular; sem valor, o dia seguinte ao último simulado (ou hoje, se nenhum foi).
        viagens: Viagens de ônibus no dia, de 2 a 40 (padrão 12).
        seed: Semente do sorteio, de 0 a 10.000; sem valor, sai da data (ordinal do dia módulo 10.000).
        enderecos: Se verdadeiro, consulta rua e bairro de cada ocorrência na camada oficial da Prefeitura.
    """

    data: date | None = None  # padrão: o dia seguinte ao último simulado
    viagens: int = Field(default=12, ge=2, le=40)
    seed: int | None = Field(default=None, ge=0, le=10_000)
    enderecos: bool = True  # consulta rua e bairro na camada oficial da Prefeitura


class DiaResponse(BaseModel):
    """Resultado de um dia simulado: o resumo do agente de percepção e o placar contra o gabarito.

    Attributes:
        resumo: O que o agente de percepção fez no dia (viagens, eventos, ocorrências criadas ou
            atualizadas e candidatos descartados).
        placar: Comparação das ocorrências com o gabarito do mundo SIMULADO (encontrados, perdidos e
            alarmes falsos).
        simulado: Sempre True: o dia vem do simulador.
    """

    resumo: ResumoDia
    placar: Placar
    simulado: bool = True


@router.get("/mundo")
async def mundo(request: Request) -> dict:
    """Devolve o mundo SIMULADO: traçado da rota, semáforos, lombadas conhecidas e o gabarito inteiro.

    O traçado vem em pontos a cada 25 m, até o menor entre a extensão do mundo e o comprimento da rota.
    O gabarito traz os problemas escondidos, os semáforos apagados e as lombadas não cadastradas, cada um
    com posição na rota e coordenadas. A resposta também diz qual detector de visão está em uso e qual
    armazenamento (ou a queda para memória, se houve).
    """
    pre = _pre(request)
    fim = min(pre.mundo.extensao_m, pre.rota.comprimento_m)
    passo = 25.0
    tracado = [pre.rota.ponto(i * passo) for i in range(int(fim // passo) + 1)]

    def ponto(posicao_m: float) -> dict:
        """Devolve `{"posicao_m", "lat", "lon"}` para uma posição na rota, em metros desde o início."""
        lat, lon = pre.rota.ponto(posicao_m)
        return {"posicao_m": posicao_m, "lat": lat, "lon": lon}

    return {
        "simulado": True,
        "aviso": "Mundo SIMULADO. O gabarito é usado só pelo simulador e pelo placar.",
        "rota": {"linha": pre.rota.linha, "nome": pre.rota.nome, "extensao_m": fim,
                 "fonte": "GTFS SMTR, Prefeitura do Rio de Janeiro",
                 "pontos": [[round(la, 6), round(lo, 6)] for la, lo in tracado]},
        "semaforos": [ponto(s.posicao_m) for s in pre.mundo.semaforos],
        "lombadas_conhecidas": [ponto(lomb.posicao_m) for lomb in pre.mundo.lombadas if lomb.conhecida],
        "gabarito": {
            "problemas": [{**p.model_dump(), **ponto(p.posicao_m)} for p in pre.mundo.problemas],
            "semaforos_apagados": [ponto(s.posicao_m) for s in pre.mundo.semaforos if s.apagado],
            "lombadas_nao_cadastradas": [ponto(lomb.posicao_m) for lomb in pre.mundo.lombadas if not lomb.conhecida],
        },
        "detector_visao": pre.detector.nome,
        "store": pre.store_fallback or type(pre.store).__name__,
    }


@router.put("/mundo")
async def trocar_mundo(novo: Mundo, request: Request) -> dict:
    """Troca o mundo SIMULADO (e o gabarito dele); o próximo dia simulado roda no mundo novo.

    O normal dos trechos é apagado e aprendido de novo na próxima simulação. As ocorrências já gravadas
    ficam como estão. Devolve `{"ok": true, "problemas": <quantidade>}`; responde 422 se algum problema
    tiver rótulo fora da lista fechada do catálogo.
    """
    pre = _pre(request)
    try:
        for p in novo.problemas:
            p.id_subtipo  # levanta KeyError para rótulo fora da lista fechada
    except KeyError as exc:
        raise HTTPException(status_code=422, detail=f"rótulo fora da lista fechada: {exc.args[0]}") from None
    async with pre.lock:
        pre.mundo, pre.normal = novo, None
    return {"ok": True, "problemas": len(novo.problemas)}


@router.get("/viagem")
async def viagem(request: Request, seed: int = 1) -> dict:
    """Simula uma viagem e devolve a viagem, os eventos de sinal e o normal dos trechos: os dados da tela "Uma viagem".

    A viagem é do veículo SIM-001, na linha da rota (ou "867" se a rota não tiver linha), saindo às 9h
    de hoje. Não grava nada no armazenamento. Responde 422 se `seed` estiver fora de 0 a 10.000. O normal
    vem por célula da rota: p95 do pico vertical (em g) e mediana (p50) da velocidade (em km/h).
    """
    pre = _pre(request)
    if not 0 <= seed <= 10_000:
        raise HTTPException(status_code=422, detail="seed fora do intervalo")
    trip = simular_viagem(pre.mundo, pre.rota, pre.banco, id_veiculo="SIM-001", id_linha=pre.rota.linha or "867",
                          inicio=datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=9), seed=seed)
    normal = pre.normal_do_trecho()
    eventos = detectar_eventos(
        trip, normal,
        lombadas_conhecidas_m=[lomb.posicao_m for lomb in pre.mundo.lombadas if lomb.conhecida],
        semaforos_m=[s.posicao_m for s in pre.mundo.semaforos],
    )
    celulas = sorted(normal.vertical_p95)
    return {
        "simulado": True,
        "viagem": trip.model_dump(mode="json"),
        "eventos": [e.model_dump(mode="json") for e in eventos],
        "normal": {"celula_m": normal.celula_m,
                   "vertical_p95": [round(normal.vertical_p95[c], 3) for c in celulas],
                   "velocidade_p50": [round(normal.velocidade_p50[c], 1) for c in celulas]},
    }


@router.post("/dias", response_model=DiaResponse)
async def simular_um_dia(body: DiaRequest, request: Request) -> DiaResponse:
    """Simula um dia de ônibus no mundo atual; o agente de percepção grava as ocorrências no armazenamento.

    Devolve o resumo do dia e o placar contra o gabarito. Responde 409 se a trava do mesmo estado estiver
    ocupada (outro dia, troca de mundo ou reinício em andamento). Com `enderecos`, consulta rua e bairro no geocodificador oficial da Prefeitura pelo
    cliente HTTP compartilhado. POST /api/pos-dado/dia chama esta função diretamente, com a mesma
    requisição, antes de rodar o pós-dado.
    """
    pre = _pre(request)
    if pre.lock.locked():
        raise HTTPException(status_code=409, detail="já existe um dia sendo processado")
    async with pre.lock:
        dia = body.data or ((pre.ultimo_dia + timedelta(days=1)) if pre.ultimo_dia else date.today())
        seed = body.seed if body.seed is not None else dia.toordinal() % 10_000
        geocodificar = geocodificador_oficial(request.app.state.services.http) if body.enderecos else None
        resumo, placar = await rodar_dia(
            mundo=pre.mundo, rota=pre.rota, banco=pre.banco, detector=pre.detector, store=pre.store,
            dia=dia, viagens=body.viagens, seed=seed, geocodificar=geocodificar, normal=pre.normal_do_trecho(),
        )
        pre.ultimo_dia = dia
    return DiaResponse(resumo=resumo, placar=placar)


@router.get("/ocorrencias")
async def ocorrencias(request: Request, status: str | None = None, score_min: float = 0.0) -> dict:
    """Lista as ocorrências (as linhas que o pós-dado lê), da maior para a menor pontuação.

    Filtra por `status` exato, quando informado, e por pontuação mínima `score_min`. Devolve
    `{"total": <quantidade>, "ocorrencias": [...]}`.
    """
    rows = await _pre(request).store.listar_ocorrencias()
    rows = [o for o in rows if (status is None or o.status == status) and o.score >= score_min]
    rows.sort(key=lambda o: o.score, reverse=True)
    return {"total": len(rows), "ocorrencias": [o.model_dump(mode="json") for o in rows]}


@router.get("/ocorrencias/{id_ocorrencia}")
async def ocorrencia(id_ocorrencia: str, request: Request) -> dict:
    """Devolve uma ocorrência e o histórico diário dela (status, passagens e pontuação por dia); 404 se não existir."""
    store = _pre(request).store
    oc = await store.obter_ocorrencia(id_ocorrencia)
    if oc is None:
        raise HTTPException(status_code=404, detail="ocorrência não encontrada")
    return {"ocorrencia": oc.model_dump(mode="json"), "historico": await store.listar_historico(id_ocorrencia)}


@router.post("/ocorrencias/{id_ocorrencia}/revisao")
async def revisar_ocorrencia(id_ocorrencia: str, body: Revisao, request: Request) -> dict:
    """Registra a revisão humana da tela "Na rua" e devolve a ocorrência atualizada.

    `tem_problema` confirma e não muda o status; `sem_problema` diz que o agente errou e deixa a
    ocorrência `descartada`. A revisão fica em `evidencias["revisoes_humanas"]` e no `motivo`. Responde
    404 se a ocorrência não existir e 409 ao descartar uma ocorrência que já virou chamado.
    """
    try:
        oc = await registrar_revisao(_pre(request).store, id_ocorrencia, body)
    except RevisaoNaoPermitida as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    if oc is None:
        raise HTTPException(status_code=404, detail="ocorrência não encontrada")
    return {"ocorrencia": oc.model_dump(mode="json")}


@router.get("/capturas/{id_captura}")
async def captura(id_captura: str, request: Request) -> dict:
    """Devolve uma captura (quadro de câmera e o que foi detectado nele); 404 se não existir."""
    cap = await _pre(request).store.obter_captura(id_captura)
    if cap is None:
        raise HTTPException(status_code=404, detail="captura não encontrada")
    return cap.model_dump(mode="json")


@router.get("/eventos/{id_evento}")
async def evento(id_evento: str, request: Request) -> dict:
    """Devolve um evento de sinal e o trecho da série que o gerou; 404 se não existir."""
    ev = await _pre(request).store.obter_evento(id_evento)
    if ev is None:
        raise HTTPException(status_code=404, detail="evento não encontrado")
    return ev.model_dump(mode="json")


@router.get("/imagens/{arquivo}")
async def imagem(arquivo: str, request: Request) -> FileResponse:
    """Devolve um arquivo do banco de imagens; 404 se o nome não estiver no banco ou o arquivo faltar no disco."""
    banco = _pre(request).banco
    if arquivo not in banco._info or not banco.existe(arquivo):
        raise HTTPException(status_code=404, detail="imagem não encontrada")
    return FileResponse(banco.caminho(arquivo))


@router.post("/reiniciar")
async def reiniciar(request: Request) -> dict:
    """Apaga o que o pré-dado simulou e zera o último dia; devolve `{"ok": true}`.

    No Postgres, apaga só as ocorrências, o histórico, as capturas e os eventos simulados por este
    pipeline; linhas de outras fontes ficam. No armazenamento em memória, apaga tudo. O mundo e o
    normal dos trechos não mudam.
    """
    pre = _pre(request)
    async with pre.lock:
        await pre.store.limpar()
        pre.ultimo_dia = None
    return {"ok": True}
