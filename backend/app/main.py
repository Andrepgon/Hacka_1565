"""App factory: mounts /api, /health and serves the front build (SPA) at /.

    uv run uvicorn app.main:app --reload            # uses .env / environment
    LLM_FAKE=1 uv run uvicorn app.main:app --reload # no API key needed

`app` (last line) is built at import time, so `app.main:app` is the target used
locally and in deploy/Dockerfile. `uvicorn app.main:create_app --factory` also
works; tests call create_app() with their own settings.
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
logging.getLogger("httpx").setLevel(logging.WARNING)  # its INFO log prints URLs with API keys
log = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    store: ChatStore | None = None,
    prices: Prices | None = None,
    fake_script: FakeScript | None = None,
    pre_dado_store: PreDadoStore | None = None,
) -> FastAPI:
    """Build the app. Tests inject settings, store, prices and a scripted fake LLM."""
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
        try:
            await services.store.init()
        except Exception as exc:  # e.g. DATABASE_URL unreachable: boot degraded, not dead
            failed = type(services.store).__name__
            log.error("store %s failed at boot (%s); falling back to MemoryStore", failed, type(exc).__name__)
            services.store = MemoryStore()
            services.store_fallback = f"{failed} failed at boot; using MemoryStore"
        await iniciar_pre_dado(pre_dado)
        try:
            await app.state.pos_dado.init()
        except Exception as exc:  # the pós-dado must not keep the app down either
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
    app.state.rotas = EstadoRotas()  # last route plan, in memory

    normal_padrao: list = []  # the normal of the default world, learned once and shared (read-only)

    def nova_sala() -> Sala:
        """A fresh private demo: default world, nothing found yet. Route, image bank and detector are shared."""
        mundo = carregar_mundo()
        if not normal_padrao:
            normal_padrao.append(normal_do_mundo(mundo, pre_dado.rota, pre_dado.banco))
        pre = PreDado(mundo=mundo, rota=pre_dado.rota, banco=pre_dado.banco, detector=pre_dado.detector,
                      store=MemoryPreDadoStore(), normal=normal_padrao[0])
        return Sala(pre_dado=pre, pos_dado=MemoryPosDadoStore(), rotas=EstadoRotas())

    app.state.salas = Salas(nova_sala) if settings.salas_por_visitante else None

    @app.middleware("http")
    async def sala_do_visitante(request: Request, call_next):
        """Each browser gets its own sala (cookie). curl and scripts without the cookie share app.state."""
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
        return await health_report(services)

    @app.get("/", include_in_schema=False)
    async def raiz():
        """The deploy opens on the welcome illustration; its last button leads into the app (/hoje, /chamados)."""
        return RedirectResponse("/boas-vindas", status_code=307)

    @app.get("/chamados", include_in_schema=False)
    @app.get("/operador", include_in_schema=False)
    async def operador():
        """Operator screen of the pós-dado (plain HTML, same origin as the API)."""
        return FileResponse(Path(__file__).parent / "pos_dado" / "static" / "operador.html")

    @app.get("/boas-vindas", include_in_schema=False)
    async def boas_vindas():
        """Welcome page: a fixed illustration of the whole product (one HTML file, no build)."""
        return FileResponse(Path(__file__).parent / "static" / "boas-vindas.html")

    @app.get("/hoje", include_in_schema=False)
    async def hoje():
        """Opening screen of the management app: what happened and what needs the operator (plain HTML)."""
        return FileResponse(Path(__file__).parent / "static" / "hoje.html")

    @app.get("/api/config", include_in_schema=False)
    async def config_publica():
        """Public browser config, same shape as the Vercel function V1_Site/site/api/config.js.
        The MapTiler key is a public (domain-restricted) key: it reaches the browser either way."""
        return {"maptiler_api_key": settings.maptiler_api_key or ""}

    @app.get("/rotas", include_in_schema=False)
    async def rotas():
        """Routes page of the route agent (plain HTML, same origin as the API)."""
        pagina = Path(__file__).parent / "rotas" / "static" / "rotas.html"
        if not pagina.is_file():
            raise HTTPException(status_code=404, detail="página de rotas ainda não publicada (rotas/static/rotas.html)")
        return FileResponse(pagina)

    mount_front(app, Path(settings.front_dist))
    return app


async def health_report(services: Services) -> dict:
    """'degraded' when something the chat needs is missing; optional pieces only inform."""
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
    """Serve front/dist if it exists: real files as is, any other path -> index.html (SPA)."""
    index = dist / "index.html"
    if not index.exists():
        return
    root = dist.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith(("api/", "health")):
            raise HTTPException(status_code=404)
        target = (root / path).resolve()
        if path and target.is_file() and target.is_relative_to(root):
            return FileResponse(target)
        return FileResponse(index)


app = create_app()
