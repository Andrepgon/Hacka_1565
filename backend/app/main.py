"""Fábrica da aplicação FastAPI do Olho na Pista.

Monta os roteadores sob /api (chat do template, pré-dado, pós-dado e rotas), o /health, a configuração
pública do navegador (/api/config) e as telas HTML servidas pelo próprio backend:

- `/` redireciona para `/boas-vindas` (ilustração fixa do produto);
- `/hoje` é a tela de abertura do app de gestão;
- `/chamados` e `/operador` servem a tela do operador do pós-dado;
- `/rotas` serve a página do agente de rotas.

Se `front/dist/index.html` existir (o front React do template), uma rota coringa no fim serve esse build
em qualquer caminho que nenhuma outra rota atendeu.

Também separa a demonstração por visitante ("salas", ver `app/salas.py`) e faz o boot degradado: se um
banco falhar ao iniciar, o processo sobe com armazenamento em memória.

    uv run uvicorn app.main:app --reload            # lê .env e o ambiente
    LLM_FAKE=1 uv run uvicorn app.main:app --reload # sem chave de API

`app` (última linha) é criado na importação, então `app.main:app` é o alvo usado localmente e no
deploy/Dockerfile. `uvicorn app.main:create_app --factory` também funciona; os testes chamam
create_app() com as próprias configurações.
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse

from app.agent.graph import build_graph
from app.api.chat import router as chat_router
from app.api.pre_dado import PreDado, iniciar_pre_dado, montar_pre_dado
from app.api.pre_dado import router as pre_dado_router
from app.api.pos_dado import router as pos_dado_router
from app.api.rotas import router as rotas_router
from app.cost import Prices
from app.fake_llm import FakeScript
from app.llm import ModelConfigError, make_llm, parse_cascade, set_llm
from app.services import Services
from app.settings import Settings, get_settings
from app.pos_dado.servico import reaplicar_reparos
from app.pos_dado.store import MemoryPosDadoStore, PostgresPosDadoStore
from app.pre_dado.db.store import MemoryPreDadoStore, PreDadoStore
from app.pre_dado.pipeline import normal_do_mundo
from app.pre_dado.sim.mundo import carregar_mundo
from app.rotas.agente import EstadoRotas
from app.salas import COOKIE, TTL_S, Sala, Salas, identificar
from app.store import ChatStore, MemoryStore, make_store
from app.tools import builtin as _builtin_tools  # noqa: F401  (registers the built-in tools)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # o log INFO do httpx imprime URLs com chaves de API
log = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    store: ChatStore | None = None,
    prices: Prices | None = None,
    fake_script: FakeScript | None = None,
    pre_dado_store: PreDadoStore | None = None,
) -> FastAPI:
    """Monta e devolve a aplicação FastAPI com todos os roteadores, telas e o estado compartilhado.

    Cria o LLM (falso com LLM_FAKE=1 ou com `fake_script`), os serviços do chat, o estado do pré-dado e o
    armazenamento do pós-dado (Postgres quando há DATABASE_URL, senão memória). Esse é o estado
    compartilhado em `app.state`, usado por quem chega sem o cookie de sala. Os testes injetam as
    dependências pelos argumentos.

    Args:
        settings: Configurações; sem valor, usa `get_settings()` (ambiente e .env).
        store: Armazenamento dos chats do template; sem valor, `make_store(settings)` escolhe.
        prices: Tabela de preços do LLM; sem valor, a do `prices.yaml`.
        fake_script: Roteiro do modelo falso para os testes; quando presente, o LLM é o falso.
        pre_dado_store: Armazenamento do pré-dado; sem valor, Postgres se houver DATABASE_URL, senão memória.

    Returns:
        A aplicação pronta para o uvicorn ou para o TestClient.
    """
    settings = settings or get_settings()
    llm = make_llm(settings, prices=prices, script=fake_script)
    set_llm(llm)
    services = Services(
        settings=settings,
        llm=llm,
        store=store or make_store(settings),
        http=httpx.AsyncClient(timeout=httpx.Timeout(15.0)),
        graph=build_graph(),
    )
    pre_dado = montar_pre_dado(settings, pre_dado_store)
    pos_dado = PostgresPosDadoStore(settings.database_url) if settings.database_url else MemoryPosDadoStore()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """Inicia os armazenamentos no boot e, no desligamento, fecha o cliente HTTP e os armazenamentos.

        Cada armazenamento que falha ao iniciar é trocado por um em memória e o processo sobe mesmo assim
        (boot degradado, docs/CONTRATO.md). A queda do store dos chats fica em `services.store_fallback`
        e aparece no /health; a do pré-dado fica em `PreDado.store_fallback` e aparece em
        GET /api/pre-dado/mundo; a do pós-dado só vai para o log. Depois reaplica no mundo simulado
        compartilhado os reparos bons já registrados no pós-dado, para um reinício não trazer de volta um
        problema que a equipe consertou.

        Args:
            app: A aplicação que está subindo.

        Yields:
            Nada; o controle volta ao FastAPI enquanto a aplicação atende.
        """
        try:
            await services.store.init()
        except Exception as exc:  # ex.: DATABASE_URL inacessível; o app sobe degradado em vez de cair
            failed = type(services.store).__name__
            log.error("store %s failed at boot (%s); falling back to MemoryStore", failed, type(exc).__name__)
            services.store = MemoryStore()
            services.store_fallback = f"{failed} failed at boot; using MemoryStore"
        await iniciar_pre_dado(pre_dado)
        try:
            await app.state.pos_dado.init()
        except Exception as exc:  # o pós-dado também não pode derrubar o app
            log.error("pos-dado store failed at boot (%s); using memory", type(exc).__name__)
            app.state.pos_dado = MemoryPosDadoStore()
        reaplicar_reparos(pre_dado.mundo, pre_dado.rota, app.state.pos_dado)
        yield
        await services.http.aclose()
        await services.store.close()
        await pre_dado.store.close()
        await app.state.pos_dado.close()

    app = FastAPI(title="Olho na Pista", lifespan=lifespan)
    app.state.services = services
    app.state.pre_dado = pre_dado
    app.state.pos_dado = pos_dado
    app.state.rotas = EstadoRotas()  # último plano de rotas, em memória

    # Normal do mundo padrão, aprendido na primeira sala e reaproveitado por todas (só leitura). Aprender
    # o normal simula 20 viagens de histórico; a lista serve de caixa para guardar o valor dentro do closure.
    normal_padrao: list = []

    def nova_sala() -> Sala:
        """Cria e devolve uma demonstração privada nova: mundo padrão e nada encontrado ainda.

        A rota, o banco de imagens e o detector de visão são os do estado compartilhado, e o normal dos
        trechos é o de `normal_padrao`. O mundo, o armazenamento do pré-dado, o do pós-dado e o plano de
        rotas são novos e ficam em memória.

        Returns:
            A sala pronta para `Salas.obter`.
        """
        mundo = carregar_mundo()
        if not normal_padrao:
            normal_padrao.append(normal_do_mundo(mundo, pre_dado.rota, pre_dado.banco))
        pre = PreDado(mundo=mundo, rota=pre_dado.rota, banco=pre_dado.banco, detector=pre_dado.detector,
                      store=MemoryPreDadoStore(), normal=normal_padrao[0])
        return Sala(pre_dado=pre, pos_dado=MemoryPosDadoStore(), rotas=EstadoRotas())

    app.state.salas = Salas(nova_sala) if settings.salas_por_visitante else None

    @app.middleware("http")
    async def sala_do_visitante(request: Request, call_next):
        """Marca em `request.state.sala_id` a sala do visitante e devolve a resposta da rota.

        Um navegador ganha a própria sala pelo cookie `olho_sala`; na primeira visita o cookie é gravado
        na resposta (duração `TTL_S`, httponly). curl e scripts sem o cookie ficam com `sala_id = None` e
        usam o estado compartilhado de `app.state`. Com SALAS_POR_VISITANTE=0 todos ficam com None.

        Args:
            request: Requisição recebida.
            call_next: Próximo passo da pilha do FastAPI.

        Returns:
            A resposta da rota, com o cookie da sala quando ele acabou de ser criado.
        """
        sala_id, marcar = identificar(request) if app.state.salas is not None else (None, False)
        request.state.sala_id = sala_id
        response = await call_next(request)
        if marcar:
            response.set_cookie(COOKIE, sala_id, max_age=TTL_S, path="/", samesite="lax", httponly=True)
        return response
    app.include_router(chat_router, prefix="/api")
    app.include_router(pre_dado_router, prefix="/api")
    app.include_router(pos_dado_router, prefix="/api")
    app.include_router(rotas_router, prefix="/api")

    @app.get("/health")
    async def health():
        """Informa se o processo está de pé e o estado do LLM, dos modelos e do store dos chats.

        Responde sempre 200, com `status` "ok" ou "degraded" e o detalhe em `checks` (ver `health_report`).
        """
        return await health_report(services)

    @app.get("/", include_in_schema=False)
    async def raiz():
        """Redireciona (307) para /boas-vindas; o último botão dessa ilustração leva ao app (/hoje, /chamados)."""
        return RedirectResponse("/boas-vindas", status_code=307)

    @app.get("/chamados", include_in_schema=False)
    @app.get("/operador", include_in_schema=False)
    async def operador():
        """Serve a tela do operador do pós-dado (HTML puro, na mesma origem da API) em /chamados e /operador."""
        return FileResponse(Path(__file__).parent / "pos_dado" / "static" / "operador.html")

    @app.get("/boas-vindas", include_in_schema=False)
    async def boas_vindas():
        """Serve a página de boas-vindas: uma ilustração fixa do produto inteiro (um arquivo HTML, sem build)."""
        return FileResponse(Path(__file__).parent / "static" / "boas-vindas.html")

    @app.get("/hoje", include_in_schema=False)
    async def hoje():
        """Serve a tela de abertura do app de gestão: o que aconteceu e o que precisa do operador (HTML puro)."""
        return FileResponse(Path(__file__).parent / "static" / "hoje.html")

    @app.get("/api/config", include_in_schema=False)
    async def config_publica():
        """Devolve a configuração pública do navegador: `{"maptiler_api_key": ...}`, texto vazio se não houver.

        Tem o mesmo formato da função do Vercel V1_Site/site/api/config.js. A chave do MapTiler (serviço
        de mapas) é pública e restrita por domínio: chega ao navegador de qualquer jeito.
        """
        return {"maptiler_api_key": settings.maptiler_api_key or ""}

    @app.get("/rotas", include_in_schema=False)
    async def rotas():
        """Serve a página do agente de rotas (HTML puro, na mesma origem da API).

        Raises:
            HTTPException: 404 se `rotas/static/rotas.html` não existir no disco.
        """
        pagina = Path(__file__).parent / "rotas" / "static" / "rotas.html"
        if not pagina.is_file():
            raise HTTPException(status_code=404, detail="página de rotas ainda não publicada (rotas/static/rotas.html)")
        return FileResponse(pagina)

    mount_front(app, Path(settings.front_dist))
    return app


async def health_report(services: Services) -> dict:
    """Monta o relatório do /health a partir do LLM, da cascata de modelos e do store dos chats do template.

    O status é "degraded" quando falta a chave da OpenAI (fora do LLM_FAKE), quando a cascata de algum papel
    (router, answer, embeddings, web_search) não é válida, ou quando o store dos chats está inacessível ou
    caiu para memória no boot. MapTiler e o build do front só informam e não mudam o status. Os
    armazenamentos do pré-dado e do pós-dado não entram na conta.

    Args:
        services: Serviços do app, com as configurações e o store dos chats.

    Returns:
        `{"status": "ok" | "degraded", "checks": {nome: estado}}`, com as chaves `llm`, `models`, `store`,
        `maptiler` e `front` em `checks`.
    """
    s = services.settings
    checks: dict[str, str] = {}
    if s.llm_fake:
        checks["llm"] = "fake"
    elif not s.openai_api_key:
        checks["llm"] = "missing OPENAI_API_KEY"
    else:
        checks["llm"] = "ok"
    try:
        for role in ("router", "answer", "embeddings", "web_search"):
            parse_cascade(s.cascade_for(role), role)
        checks["models"] = "ok"
    except ModelConfigError as exc:
        checks["models"] = str(exc)
    if services.store_fallback:
        checks["store"] = services.store_fallback
    else:
        checks["store"] = type(services.store).__name__ if await services.store.ping() else "unreachable"
    checks["maptiler"] = "ok" if s.maptiler_api_key else "not configured (optional)"
    checks["front"] = "ok" if (Path(s.front_dist) / "index.html").exists() else "not built (optional)"

    required_ok = checks["llm"] in ("ok", "fake") and checks["models"] == "ok" and checks["store"] != "unreachable" and not services.store_fallback
    return {"status": "ok" if required_ok else "degraded", "checks": checks}


def mount_front(app: FastAPI, dist: Path) -> None:
    """Registra a rota coringa que serve o build do front React do template, se ele existir.

    Sem `index.html` em `dist`, não registra nada. Com ele, a rota `/{path:path}` atende qualquer caminho
    que as rotas anteriores não atenderam: arquivo real dentro de `dist` sai como está, o resto recebe
    `index.html` (SPA, aplicação de página única).

    Args:
        app: Aplicação onde a rota é registrada; tem de ser chamada depois das outras rotas.
        dist: Pasta do build do front (`front/dist` por padrão).
    """
    index = dist / "index.html"
    if not index.exists():
        return
    root = dist.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        """Devolve o arquivo pedido de `dist`, ou `index.html` para qualquer outro caminho.

        Args:
            path: Caminho pedido, sem a barra inicial.

        Returns:
            O arquivo, se ele existir dentro de `dist`; senão, `index.html`.

        Raises:
            HTTPException: 404 para caminhos que começam com "api/" ou "health".
        """
        if path.startswith(("api/", "health")):
            raise HTTPException(status_code=404)
        target = (root / path).resolve()
        if path and target.is_file() and target.is_relative_to(root):
            return FileResponse(target)
        return FileResponse(index)


app = create_app()
