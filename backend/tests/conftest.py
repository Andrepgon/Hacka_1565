"""Preparação de todos os testes: sem rede, LLM (modelo de linguagem) falso roteirizado e store em memória.

Liga ``LLM_FAKE``, bloqueia a rede fora do loopback com um audit hook (desliga com
``RUN_REAL_LLM_TESTS=1``), isola o RAG (busca nos documentos) do ``.env`` local e oferece a
fábrica ``make_client`` e os helpers de SSE (Server-Sent Events, o fluxo de eventos do chat).

Uso num teste:

    async def test_x(make_client):
        client, script = make_client()
        script.push("router", {"reason": "...", "action": "answer"})
        script.push("answer", "Olá!")
        events = await post_chat(client, message="oi")
"""

import contextlib
import ipaddress
import json
import os
import sys

# Antes de qualquer import do app: o app criado no nível do módulo em app.main não pode exigir chave.
os.environ["LLM_FAKE"] = "1"
# Um backend/rag_index/ local (deixado por um ingest de verdade) não pode vazar para os testes.
os.environ["RAG_INDEX_DIR"] = os.path.join(os.path.dirname(__file__), "_no_rag_index")

import httpx  # noqa: E402
import pytest  # noqa: E402

import app.rag.config as rag_config  # noqa: E402
from app.fake_llm import FakeScript  # noqa: E402
from app.main import create_app  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.store import MemoryStore  # noqa: E402

# ---------------------------------------------------------------------------
# Sem rede por padrão: um audit hook veta consultas de DNS e conexões de socket
# que saem da máquina. Para liberar, use RUN_REAL_LLM_TESTS=1.
# ---------------------------------------------------------------------------

NETWORK_ALLOWED = os.environ.get("RUN_REAL_LLM_TESTS") == "1"
LOOPBACK_NAMES = frozenset({"localhost", "localhost.", "ip6-localhost"})


def stays_on_this_machine(host) -> bool:
    """Diz se o destino fica nesta máquina (loopback) e pode ser usado no teste.

    Args:
        host: nome ou IP do destino, em ``str`` ou ``bytes``; pode vir com ``%zona`` (IPv6).
            ``None`` e texto vazio contam como locais.

    Returns:
        True para ``localhost``, nomes de loopback e IPs de loopback; False para o resto,
        inclusive nomes que não são IP.
    """
    if isinstance(host, bytes):
        host = host.decode(errors="replace")
    if host is None or host == "" or str(host).lower() in LOOPBACK_NAMES:
        return True
    with contextlib.suppress(ValueError):
        return ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    return False


def offline_audit(event: str, args: tuple) -> None:
    """Audit hook que recusa DNS e conexão para fora da máquina; não faz nada com rede liberada.

    Args:
        event: nome do evento de auditoria do Python; só ``socket.getaddrinfo`` e
            ``socket.connect`` são olhados.
        args: argumentos do evento; o host é o 1º de ``getaddrinfo`` ou o 1º item do endereço
            de ``connect``. Endereço que não é tupla (socket AF_UNIX) passa.

    Raises:
        ConnectionRefusedError: quando o host não fica nesta máquina e ``RUN_REAL_LLM_TESTS``
            não é ``1``.
    """
    if NETWORK_ALLOWED:
        return
    if event == "socket.getaddrinfo":
        host = args[0]
    elif event == "socket.connect":
        target = args[1]
        # Endereço de socket AF_UNIX (caminho de arquivo): não sai da máquina.
        if not isinstance(target, tuple):
            return
        host = target[0]
    else:
        return
    if not stays_on_this_machine(host):
        raise ConnectionRefusedError(f"offline test run: blocked {event} to {host!r}")


sys.addaudithook(offline_audit)

# As opções RAG_* também vêm de arquivos .env: o .env local de quem desenvolve não pode mudar os testes.
rag_config.ENV_FILES = ()


# ---------------------------------------------------------------------------
# Fábrica do app e do cliente
# ---------------------------------------------------------------------------


def make_settings(**overrides) -> Settings:
    """Devolve Settings de teste sem ler ``.env``: LLM falso, sem chaves, sem banco e sem front.

    Args:
        **overrides: campos de Settings que substituem os valores de teste.
    """
    base = {"llm_fake": True, "openai_api_key": "", "app_scope": "", "database_url": "", "sqlite_path": "",
            "maptiler_api_key": "", "front_dist": "does-not-exist"}
    return Settings(_env_file=None, **{**base, **overrides})


@pytest.fixture
async def make_client():
    """Fixture que entrega uma fábrica de apps de teste e fecha todos os clientes no fim do teste.

    Yields:
        Função ``factory(**overrides)`` que devolve ``(client, script)``.
    """
    clients: list[httpx.AsyncClient] = []

    def factory(**overrides):
        """Cria um app novo com store em memória e devolve ``(client, script)``.

        Args:
            **overrides: campos de Settings repassados a ``make_settings``.

        Returns:
            Tupla ``(client, script)``: o cliente HTTP ligado ao app por ASGI (com o app em
            ``client.app``) e o ``FakeScript`` onde o teste empilha as respostas do LLM falso.
        """
        script = FakeScript()
        app = create_app(make_settings(**overrides), store=MemoryStore(), fake_script=script)
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        # Guarda o app no cliente para o teste conferir o store.
        client.app = app
        clients.append(client)
        return client, script

    yield factory
    for c in clients:
        await c.aclose()


def parse_sse(body: str) -> list[dict]:
    """Lê um corpo SSE e devolve, em ordem, o JSON de cada linha ``data:``."""
    events = []
    for frame in body.split("\n\n"):
        for line in frame.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))
    return events


async def post_chat(client: httpx.AsyncClient, **body) -> list[dict]:
    """Envia ``body`` como JSON para ``/api/chat``, confere 200 e ``text/event-stream`` e devolve os eventos SSE."""
    resp = await client.post("/api/chat", json=body)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/event-stream")
    return parse_sse(resp.text)


def types(events: list[dict]) -> list[str]:
    """Devolve o campo ``type`` de cada evento, na ordem."""
    return [e["type"] for e in events]


def text_of(events: list[dict]) -> str:
    """Junta o texto de todos os eventos ``text.delta``, na ordem."""
    return "".join(e["text"] for e in events if e["type"] == "text.delta")


def decision(action: str, **fields) -> dict:
    """Monta uma decisão do roteador do chat com a ação dada, ``reason`` fixo e campos extras."""
    return {"reason": "teste", "action": action, **fields}
