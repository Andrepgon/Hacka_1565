"""The ONLY place that talks to an LLM provider.

    result = await call_model("answer", messages, ledger=ledger, on_delta=print)

- Roles map to cascades from env: MODEL_ROUTER, MODEL_ANSWER, MODEL_EMBEDDINGS
  (and MODEL_WEB_SEARCH, default = MODEL_ROUTER). Format: "openai:model,openai:backup".
  The first model is primary; on error the next one is tried, in order.
- `schema=` asks for structured output (strict JSON schema) and validates it
  with pydantic in code. Invalid output gives `parsed=None`, never an exception.
- `on_delta=` streams text pieces to a callback.
- Every call is priced from prices.yaml and recorded in the turn's CostLedger.
  The ledger refuses a call (BudgetExceeded) before it goes out if the
  estimate would pass the turn budget.
- LLM_FAKE=1 (or an injected FakeProvider in tests) swaps the provider for
  `app.fake_llm.FakeChatModel`; nothing else changes.
"""

import copy
import hashlib
import logging
import re
import secrets
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    message_chunk_to_message,
)
from pydantic import BaseModel, ValidationError

from app.cost import BudgetExceeded, CallRecord, CostLedger, Prices
from app.fake_llm import FakeChatModel, FakeScript
from app.memory import estimate_tokens
from app.settings import Settings

log = logging.getLogger(__name__)

SUPPORTED_PROVIDERS = ("openai",)


class ModelConfigError(Exception):
    """Role not configured, bad cascade format or missing API key."""


class ModelUnavailableError(Exception):
    """The whole cascade failed. `ref` goes to the `error` SSE event and the log."""

    def __init__(self, role: str, ref: str, message: str):
        super().__init__(f"{role}: {message} (ref={ref})")
        self.role, self.ref = role, ref


@dataclass
class ModelResult:
    text: str
    message: AIMessage
    model: str
    parsed: Any = None
    tool_calls: list[dict] = field(default_factory=list)  # [{"id", "name", "args"}]
    annotations: list[dict] = field(default_factory=list)  # url citations (web search)
    tokens_in: int = 0
    tokens_out: int = 0
    usd_micros: int = 0


# ---------------------------------------------------------------------------
# Providers: role -> list of (model_name, chat model)
# ---------------------------------------------------------------------------


MODEL_SPEC = re.compile(r"^(?P<provider>[a-z]+):(?P<model>\S+)$")


def parse_cascade(raw: str, role: str) -> list[str]:
    """'openai:a, openai:b' -> ['a', 'b'] (order kept, repeats dropped)."""
    specs = [chunk.strip() for chunk in raw.split(",") if chunk.strip()]
    if not specs:
        raise ModelConfigError(f"model role {role!r} is not configured")
    models: dict[str, None] = {}
    for spec in specs:
        m = MODEL_SPEC.match(spec)
        if m is None or m["provider"] not in SUPPORTED_PROVIDERS:
            raise ModelConfigError(f"model role {role!r}: use 'openai:model', got {spec!r}")
        models.setdefault(m["model"], None)
    return list(models)


class ModelProvider(Protocol):
    def chat_models(self, role: str) -> list[tuple[str, BaseChatModel]]: ...
    async def embed(self, model: str, texts: list[str]) -> list[list[float]]: ...


class OpenAIProvider:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._cache: dict[str, list[tuple[str, BaseChatModel]]] = {}

    def chat_models(self, role: str) -> list[tuple[str, BaseChatModel]]:
        if role not in self._cache:
            if not self.settings.openai_api_key:
                raise ModelConfigError("OPENAI_API_KEY is missing (or run with LLM_FAKE=1)")
            from langchain_openai import ChatOpenAI  # only import of the SDK in the app

            names = parse_cascade(self.settings.cascade_for(role), role)
            self._cache[role] = [
                (n, ChatOpenAI(model=n, api_key=self.settings.openai_api_key, stream_usage=True,
                               timeout=self.settings.llm_timeout_s, max_retries=1))
                for n in names
            ]
        return self._cache[role]

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        if not self.settings.openai_api_key:
            raise ModelConfigError("OPENAI_API_KEY is missing (or run with LLM_FAKE=1)")
        from langchain_openai import OpenAIEmbeddings

        client = OpenAIEmbeddings(model=model, api_key=self.settings.openai_api_key)
        return await client.aembed_documents(texts)


class FakeProvider:
    """Same cascades as the real provider, but every model is a FakeChatModel."""

    def __init__(self, settings: Settings, script: FakeScript | None = None):
        self.settings = settings
        self.script = script or FakeScript()

    def chat_models(self, role: str) -> list[tuple[str, BaseChatModel]]:
        names = parse_cascade(self.settings.cascade_for(role), role)
        return [(n, FakeChatModel(model_name=n, role=role, script=self.script)) for n in names]

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        return [fake_embedding(t) for t in texts]


def fake_embedding(text: str, dim: int = 64) -> list[float]:
    """Deterministic bag-of-words vector: similar texts get similar vectors."""
    vec = [0.0] * dim
    for word in re.findall(r"\w+", text.lower()):
        h = int(hashlib.md5(word.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0
    norm = sum(v * v for v in vec) ** 0.5 or 1.0
    return [v / norm for v in vec]


# ---------------------------------------------------------------------------
# Strict JSON schema (OpenAI structured outputs / strict tools)
# ---------------------------------------------------------------------------

# Keywords OpenAI strict mode rejects or that only add noise. Add here if the API complains.
UNSUPPORTED_KEYWORDS = {"default", "title", "examples"}


def openai_strict_schema(model: type[BaseModel]) -> dict:
    """Pydantic model -> JSON schema accepted by OpenAI strict mode.

    Every property becomes required; optional ones become nullable. Objects
    get additionalProperties=false.
    """
    schema = copy.deepcopy(model.model_json_schema())
    _make_strict(schema)
    return schema


def _make_strict(node: Any) -> None:
    if isinstance(node, list):
        for item in node:
            _make_strict(item)
        return
    if not isinstance(node, dict):
        return
    for key in UNSUPPORTED_KEYWORDS:
        node.pop(key, None)
    props = node.get("properties")
    if isinstance(props, dict):
        required = set(node.get("required", []))
        for name, prop in list(props.items()):
            _make_strict(prop)
            if name not in required and not _is_nullable(prop):
                wrapped: dict = {"anyOf": [prop, {"type": "null"}]}
                if "description" in prop:
                    wrapped["description"] = prop.pop("description")
                props[name] = wrapped
        node["required"] = list(props)
        node["additionalProperties"] = False
    for key, value in node.items():
        if key in ("$defs", "definitions"):
            for sub in value.values():
                _make_strict(sub)
        elif key != "properties":
            _make_strict(value)


def _is_nullable(prop: dict) -> bool:
    if prop.get("type") == "null":
        return True
    return any(isinstance(o, dict) and o.get("type") == "null" for o in prop.get("anyOf", []))


def response_format_for(schema: type[BaseModel]) -> dict:
    return {
        "type": "json_schema",
        "json_schema": {"name": schema.__name__, "schema": openai_strict_schema(schema), "strict": True},
    }


# ---------------------------------------------------------------------------
# Message helpers
# ---------------------------------------------------------------------------


def to_messages(messages: list[BaseMessage | dict]) -> list[BaseMessage]:
    """Accept LangChain messages or {"role", "content"} dicts."""
    out: list[BaseMessage] = []
    for m in messages:
        if isinstance(m, BaseMessage):
            out.append(m)
        elif m["role"] == "system":
            out.append(SystemMessage(m["content"]))
        elif m["role"] == "assistant":
            out.append(AIMessage(m["content"]))
        else:
            out.append(HumanMessage(m["content"]))
    return out


def message_text(msg: BaseMessage) -> str:
    content = msg.content
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") in ("text", "output_text"):
            parts.append(block.get("text", ""))
    return "".join(parts)


def message_annotations(msg: BaseMessage) -> list[dict]:
    """URL citations from a Responses API message (web search)."""
    if isinstance(msg.content, str):
        return []
    found = []
    for block in msg.content:
        if isinstance(block, dict):
            for ann in block.get("annotations") or []:
                if isinstance(ann, dict) and ann.get("url"):
                    found.append({"url": ann["url"], "title": ann.get("title") or ann["url"]})
    return found


def _parse_json(schema: type[BaseModel], text: str) -> Any:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return schema.model_validate_json(cleaned)
    except (ValidationError, ValueError) as exc:
        # Field paths and error types only: str(exc) would copy the model output into the log.
        if isinstance(exc, ValidationError):
            detail = [(".".join(map(str, e["loc"])) or "<root>", e["type"])
                      for e in exc.errors(include_input=False, include_url=False)][:5]
        else:
            detail = type(exc).__name__
        log.warning("structured output did not match %s: %s", schema.__name__, detail)
        return None


def _token_counts(msg: AIMessage) -> tuple[int, int, int]:
    """(prompt, completion, prompt served from cache) from LangChain usage metadata."""
    usage = dict(msg.usage_metadata or {})
    details = usage.get("input_token_details") or {}
    return usage.get("input_tokens") or 0, usage.get("output_tokens") or 0, details.get("cache_read") or 0


class _StreamStarted(Exception):
    """A model failed after text already reached the user: no fallback possible."""


# ---------------------------------------------------------------------------
# call_model
# ---------------------------------------------------------------------------


class LLM:
    def __init__(self, settings: Settings, provider: ModelProvider, prices: Prices):
        self.settings, self.provider, self.prices = settings, provider, prices

    async def call(
        self,
        role: str,
        messages: list[BaseMessage | dict],
        *,
        schema: type[BaseModel] | None = None,
        tools: list[dict] | None = None,
        tool_choice: str | None = None,
        builtin_tools: list[dict] | None = None,
        on_delta: Callable[[str], None] | None = None,
        ledger: CostLedger | None = None,
    ) -> ModelResult:
        msgs = to_messages(messages)
        candidates = self.provider.chat_models(role)

        if ledger is not None:
            prompt_tokens = sum(estimate_tokens(message_text(m)) for m in msgs)
            ledger.ensure_room(self.prices.estimate([n for n, _ in candidates], prompt_tokens,
                                                    self.settings.estimate_output_tokens))

        extra_tools = (builtin_tools or []) + (tools or [])
        failed: list[str] = []
        t0 = time.monotonic_ns()
        msg: AIMessage | None = None
        model_name = ""
        last_error: Exception | None = None
        for name, base in candidates:
            bound = base.bind_tools(extra_tools, tool_choice=tool_choice) if extra_tools else base
            if schema is not None:
                bound = bound.bind(response_format=response_format_for(schema))
            config = {"run_name": f"llm:{role}:{name}"}
            try:
                if on_delta is not None and schema is None:
                    msg = await self._stream(bound, msgs, config, on_delta)
                else:
                    msg = await bound.ainvoke(msgs, config=config)
            except BudgetExceeded:
                raise
            except Exception as exc:  # try the next model in the cascade
                failed.append(f"{name}: {type(exc).__name__}")
                last_error = exc
                if isinstance(exc, _StreamStarted):
                    break
                continue
            model_name = (msg.response_metadata or {}).get("model_name") or name
            break

        if msg is None:
            ref = secrets.token_hex(6)
            log.error("all models failed role=%s ref=%s failed=%s", role, ref, failed, exc_info=last_error)
            detail = f"{type(last_error).__name__}: {last_error}" if last_error else "no model available"
            raise ModelUnavailableError(role, ref, detail) from last_error

        tokens_in, tokens_out, cached = _token_counts(msg)
        cost = self.prices.cost(model_name, tokens_in, tokens_out, cached)
        if ledger is not None:
            elapsed_ms = (time.monotonic_ns() - t0) // 1_000_000
            ledger.add(CallRecord(role, model_name, tokens_in, tokens_out, cost, elapsed_ms, failed))

        text = message_text(msg)
        return ModelResult(
            text=text,
            message=msg,
            model=model_name,
            parsed=_parse_json(schema, text) if schema is not None else None,
            tool_calls=[{"id": tc["id"], "name": tc["name"], "args": tc.get("args") or {}}
                        for tc in (msg.tool_calls or [])],
            annotations=message_annotations(msg),
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            usd_micros=cost,
        )

    @staticmethod
    async def _stream(runnable, msgs, config, on_delta) -> AIMessage:
        merged = None
        sent_any = False
        try:
            async for chunk in runnable.astream(msgs, config=config):
                piece = message_text(chunk)
                if piece:
                    on_delta(piece)
                    sent_any = True
                merged = chunk if merged is None else merged + chunk
        except Exception as exc:
            if sent_any:
                raise _StreamStarted(f"{type(exc).__name__}: {exc}") from exc
            raise
        return AIMessage(content="") if merged is None else message_chunk_to_message(merged)

    async def embed(self, texts: list[str], ledger: CostLedger | None = None) -> list[list[float]]:
        model = parse_cascade(self.settings.cascade_for("embeddings"), "embeddings")[0]
        tokens = sum(estimate_tokens(t) for t in texts)
        if ledger is not None:
            ledger.ensure_room(self.prices.cost(model, tokens, 0))
        started = time.perf_counter()
        vectors = await self.provider.embed(model, texts)
        if ledger is not None:
            ledger.add(CallRecord("embeddings", model, tokens, 0, self.prices.cost(model, tokens, 0),
                                  int((time.perf_counter() - started) * 1000)))
        return vectors


def make_llm(settings: Settings, prices: Prices | None = None, script: FakeScript | None = None) -> LLM:
    prices = prices or Prices.load()
    use_fake = settings.llm_fake or script is not None
    provider: ModelProvider = FakeProvider(settings, script) if use_fake else OpenAIProvider(settings)
    return LLM(settings, provider, prices)


# Module-level instance, set by create_app(). Code calls the functions below.
_current: LLM | None = None


def set_llm(llm: LLM) -> None:
    global _current
    _current = llm


def get_llm() -> LLM:
    if _current is None:
        raise RuntimeError("LLM not configured: call set_llm() (create_app does it)")
    return _current


async def call_model(role: str, messages: list[BaseMessage | dict], **kwargs) -> ModelResult:
    """Single entry point for chat models. See LLM.call for the arguments."""
    return await get_llm().call(role, messages, **kwargs)


async def embed_texts(texts: list[str], ledger: CostLedger | None = None) -> list[list[float]]:
    """Single entry point for embeddings (MODEL_EMBEDDINGS; fake vectors with LLM_FAKE=1)."""
    return await get_llm().embed(texts, ledger)
