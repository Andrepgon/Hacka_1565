"""Test setup: no network, scripted fake LLM, in-memory store.

Usage in a test:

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

# Before any app import: the module-level app in app.main must not need a key.
os.environ["LLM_FAKE"] = "1"
# A local backend/rag_index/ (left by a real ingest) must not leak into the tests.
os.environ["RAG_INDEX_DIR"] = os.path.join(os.path.dirname(__file__), "_no_rag_index")

import httpx  # noqa: E402
import pytest  # noqa: E402

import app.rag.config as rag_config  # noqa: E402
from app.fake_llm import FakeScript  # noqa: E402
from app.main import create_app  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.store import MemoryStore  # noqa: E402

# ---------------------------------------------------------------------------
# Offline by default: an audit hook vetoes DNS lookups and socket connects
# that leave the machine. Opt out with RUN_REAL_LLM_TESTS=1.
# ---------------------------------------------------------------------------

NETWORK_ALLOWED = os.environ.get("RUN_REAL_LLM_TESTS") == "1"
LOOPBACK_NAMES = frozenset({"localhost", "localhost.", "ip6-localhost"})


def stays_on_this_machine(host) -> bool:
    if isinstance(host, bytes):
        host = host.decode(errors="replace")
    if host is None or host == "" or str(host).lower() in LOOPBACK_NAMES:
        return True
    with contextlib.suppress(ValueError):
        return ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    return False


def offline_audit(event: str, args: tuple) -> None:
    if NETWORK_ALLOWED:
        return
    if event == "socket.getaddrinfo":
        host = args[0]
    elif event == "socket.connect":
        target = args[1]
        if not isinstance(target, tuple):  # AF_UNIX path
            return
        host = target[0]
    else:
        return
    if not stays_on_this_machine(host):
        raise ConnectionRefusedError(f"offline test run: blocked {event} to {host!r}")


sys.addaudithook(offline_audit)

# RAG_* knobs also come from .env files: a developer's local .env must not change the tests.
rag_config.ENV_FILES = ()


# ---------------------------------------------------------------------------
# App + client factory
# ---------------------------------------------------------------------------


def make_settings(**overrides) -> Settings:
    base = {"llm_fake": True, "openai_api_key": "", "app_scope": "", "database_url": "", "sqlite_path": "",
            "maptiler_api_key": "", "front_dist": "does-not-exist"}
    return Settings(_env_file=None, **{**base, **overrides})


@pytest.fixture
async def make_client():
    clients: list[httpx.AsyncClient] = []

    def factory(**overrides):
        script = FakeScript()
        app = create_app(make_settings(**overrides), store=MemoryStore(), fake_script=script)
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        client.app = app  # handy for asserting on the store
        clients.append(client)
        return client, script

    yield factory
    for c in clients:
        await c.aclose()


def parse_sse(body: str) -> list[dict]:
    events = []
    for frame in body.split("\n\n"):
        for line in frame.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))
    return events


async def post_chat(client: httpx.AsyncClient, **body) -> list[dict]:
    resp = await client.post("/api/chat", json=body)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/event-stream")
    return parse_sse(resp.text)


def types(events: list[dict]) -> list[str]:
    return [e["type"] for e in events]


def text_of(events: list[dict]) -> str:
    return "".join(e["text"] for e in events if e["type"] == "text.delta")


def decision(action: str, **fields) -> dict:
    return {"reason": "teste", "action": action, **fields}
