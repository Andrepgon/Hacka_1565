"""O ÚNICO ponto do app que fala com um provedor de LLM (modelo de linguagem).

    result = await call_model("answer", messages, ledger=ledger, on_delta=print)

Quem chama no produto: o agente de julgamento do pós-dado (`pos_dado/agente.py`, papel
`answer`), o teste de conexão de `api/pos_dado.py` (papel `answer`), a visão do pré-dado
(`pre_dado/visao/detector.py`, papel `router`) e o agente de rotas (`rotas/agente.py`, papel
`answer`). A pilha do chat do template (`agent/`, `guardrails.py`, `tools/builtin.py`) também
chama `call_model`, e o RAG do template chama `embed_texts`.

- Cada papel vira uma cascata lida do ambiente: MODEL_ROUTER, MODEL_ANSWER, MODEL_EMBEDDINGS
  (e MODEL_WEB_SEARCH, que por padrão repete MODEL_ROUTER). Formato:
  "openai:modelo,openai:reserva". O primeiro modelo é o principal; se ele falhar, o próximo é
  tentado, na ordem.
- `schema=` pede saída estruturada (JSON schema estrito) e a valida com pydantic no código.
  Saída inválida dá `parsed=None`, nunca exceção.
- `on_delta=` manda os pedaços de texto para uma função, à medida que chegam (streaming).
- Toda chamada tem o preço calculado com prices.yaml. Só quando quem chama passa `ledger=`
  (um CostLedger), a chamada é registrada e conferida contra o orçamento: o ledger recusa a
  chamada (BudgetExceeded) antes de ela sair, se a estimativa passar do orçamento do turno.
  Sem `ledger`, não há teto de custo nem registro. Os chamadores do produto listados acima
  não passam `ledger`; só o chat do template passa.
- LLM_FAKE=1 (ou um FakeProvider injetado nos testes) troca o provedor por
  `app.fake_llm.FakeChatModel`; o resto do caminho não muda.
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
    """Papel sem cascata configurada, cascata mal escrita ou falta de OPENAI_API_KEY."""


class ModelUnavailableError(Exception):
    """Todos os modelos da cascata falharam.

    No chat do template, a `ref` vai para o evento SSE (Server-Sent Events) `error` e para o log,
    para cruzar os dois.

    Attributes:
        role: Papel da chamada que falhou (`router`, `answer`, `web_search`...).
        ref: 12 caracteres hexadecimais aleatórios, os mesmos gravados no log.
    """

    def __init__(self, role: str, ref: str, message: str):
        """Guarda o papel e a ref e monta a mensagem `"<papel>: <detalhe> (ref=<ref>)"`.

        Args:
            role: Papel da chamada.
            ref: Referência curta do erro, igual à do log.
            message: Detalhe da última falha (tipo e texto da exceção).
        """
        super().__init__(f"{role}: {message} (ref={ref})")
        self.role, self.ref = role, ref


@dataclass
class ModelResult:
    """Resultado de uma chamada de chat, já com tokens e preço.

    Attributes:
        text: Texto da resposta (só os blocos de texto, juntos).
        message: Mensagem original do LangChain, com as chamadas de ferramenta e os metadados.
        model: Nome do modelo que respondeu (o informado pelo provedor ou, sem ele, o da cascata).
        parsed: Instância do `schema` pedido, ou None quando não houve `schema` ou a saída
            não passou na validação.
        tool_calls: Chamadas de ferramenta pedidas pelo modelo, cada uma
            `{"id", "name", "args"}`; lista vazia se não houve.
        annotations: Citações de URL da busca web, cada uma `{"url", "title"}`; lista vazia
            se não houve.
        tokens_in: Tokens de entrada informados pelo provedor (0 se ele não informou).
        tokens_out: Tokens de saída informados pelo provedor (0 se ele não informou).
        usd_micros: Custo da chamada em micro-USD (1 USD = 1.000.000), calculado com prices.yaml.
    """

    text: str
    message: AIMessage
    model: str
    parsed: Any = None
    tool_calls: list[dict] = field(default_factory=list)
    annotations: list[dict] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    usd_micros: int = 0


# ---------------------------------------------------------------------------
# Provedores: papel -> lista de (nome do modelo, modelo de chat)
# ---------------------------------------------------------------------------


MODEL_SPEC = re.compile(r"^(?P<provider>[a-z]+):(?P<model>\S+)$")


def parse_cascade(raw: str, role: str) -> list[str]:
    """Lê a cascata de um papel e devolve os nomes dos modelos, sem o prefixo do provedor.

    Exemplo: `"openai:a, openai:b"` vira `["a", "b"]`. A ordem é mantida e os repetidos saem.

    Args:
        raw: Texto da cascata, no formato `"openai:modelo,openai:reserva"`.
        role: Papel a que a cascata pertence; só entra nas mensagens de erro.

    Returns:
        Os nomes dos modelos, na ordem em que serão tentados.

    Raises:
        ModelConfigError: A cascata está vazia, ou um item não segue `openai:modelo`
            (o único provedor aceito é `openai`).
    """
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
    """Contrato de um provedor de modelos: o real (OpenAIProvider) ou o falso (FakeProvider)."""

    def chat_models(self, role: str) -> list[tuple[str, BaseChatModel]]:
        """Devolve a cascata do papel como pares (nome do modelo, modelo de chat), na ordem."""
        ...

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        """Devolve um vetor de embedding por texto, na mesma ordem de `texts`."""
        ...


class OpenAIProvider:
    """Provedor real: monta um ChatOpenAI por modelo da cascata, com a chave das configurações."""

    def __init__(self, settings: Settings):
        """Guarda as configurações; os modelos só são criados na primeira chamada de cada papel.

        Args:
            settings: Configurações com OPENAI_API_KEY, as cascatas e LLM_TIMEOUT_S.
        """
        self.settings = settings
        self._cache: dict[str, list[tuple[str, BaseChatModel]]] = {}

    def chat_models(self, role: str) -> list[tuple[str, BaseChatModel]]:
        """Devolve a cascata do papel como pares (nome, ChatOpenAI), criada uma vez e reaproveitada.

        Cada ChatOpenAI usa o tempo máximo de LLM_TIMEOUT_S, uma nova tentativa no próprio SDK
        e informa o uso de tokens também no streaming.

        Args:
            role: Papel do modelo (`router`, `answer`, `embeddings` ou `web_search`).

        Returns:
            Pares (nome do modelo, modelo de chat), na ordem da cascata.

        Raises:
            ModelConfigError: Falta OPENAI_API_KEY ou a cascata do papel está mal escrita.
            LookupError: O papel não existe em `Settings.cascade_for`.
        """
        if role not in self._cache:
            if not self.settings.openai_api_key:
                raise ModelConfigError("OPENAI_API_KEY is missing (or run with LLM_FAKE=1)")
            from langchain_openai import ChatOpenAI  # único import do SDK no app

            names = parse_cascade(self.settings.cascade_for(role), role)
            self._cache[role] = [
                (n, ChatOpenAI(model=n, api_key=self.settings.openai_api_key, stream_usage=True,
                               timeout=self.settings.llm_timeout_s, max_retries=1))
                for n in names
            ]
        return self._cache[role]

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        """Pede à OpenAI os embeddings dos textos.

        Args:
            model: Nome do modelo de embeddings, sem o prefixo `openai:`.
            texts: Textos a transformar em vetores.

        Returns:
            Um vetor por texto, na mesma ordem de `texts`.

        Raises:
            ModelConfigError: Falta OPENAI_API_KEY.
        """
        if not self.settings.openai_api_key:
            raise ModelConfigError("OPENAI_API_KEY is missing (or run with LLM_FAKE=1)")
        from langchain_openai import OpenAIEmbeddings

        client = OpenAIEmbeddings(model=model, api_key=self.settings.openai_api_key)
        return await client.aembed_documents(texts)


class FakeProvider:
    """Provedor falso: as mesmas cascatas do real, mas cada modelo é um FakeChatModel.

    Não pede chave nem usa rede. Os nomes dos modelos continuam os da configuração, então o
    preço calculado é o mesmo da tabela prices.yaml.
    """

    def __init__(self, settings: Settings, script: FakeScript | None = None):
        """Guarda as configurações e o roteiro compartilhado por todos os modelos falsos.

        Args:
            settings: Configurações com as cascatas por papel.
            script: Roteiro de respostas dos testes; sem ele, um roteiro vazio, e a
                heurística de demonstração responde.
        """
        self.settings = settings
        self.script = script or FakeScript()

    def chat_models(self, role: str) -> list[tuple[str, BaseChatModel]]:
        """Devolve a cascata do papel como pares (nome, FakeChatModel), criados a cada chamada.

        Raises:
            ModelConfigError: A cascata do papel está mal escrita.
            LookupError: O papel não existe em `Settings.cascade_for`.
        """
        names = parse_cascade(self.settings.cascade_for(role), role)
        return [(n, FakeChatModel(model_name=n, role=role, script=self.script)) for n in names]

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        """Devolve um vetor de `fake_embedding` por texto, na mesma ordem; `model` é ignorado."""
        return [fake_embedding(t) for t in texts]


def fake_embedding(text: str, dim: int = 64) -> list[float]:
    """Devolve um vetor determinístico de saco de palavras, com norma 1.

    Cada palavra (minúscula) soma 1 na posição dada pelo seu hash MD5, módulo `dim`. Textos com
    palavras em comum dão vetores parecidos. Texto sem palavras dá o vetor de zeros.

    Args:
        text: Texto de entrada.
        dim: Tamanho do vetor.

    Returns:
        Lista de `dim` números.
    """
    vec = [0.0] * dim
    for word in re.findall(r"\w+", text.lower()):
        h = int(hashlib.md5(word.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0
    norm = sum(v * v for v in vec) ** 0.5 or 1.0
    return [v / norm for v in vec]


# ---------------------------------------------------------------------------
# JSON schema estrito (saída estruturada e ferramentas estritas da OpenAI)
# ---------------------------------------------------------------------------

# Palavras-chave que o modo estrito da OpenAI recusa ou que só acrescentam ruído.
# Acrescente aqui se a API reclamar de outra.
UNSUPPORTED_KEYWORDS = {"default", "title", "examples"}


def openai_strict_schema(model: type[BaseModel]) -> dict:
    """Converte um modelo pydantic no JSON schema que o modo estrito da OpenAI aceita.

    Toda propriedade vira obrigatória; as opcionais passam a aceitar null. Todo objeto recebe
    `additionalProperties: false`, e `default`, `title` e `examples` saem do schema.

    Args:
        model: Classe pydantic que descreve a saída esperada.

    Returns:
        Um schema novo (cópia); o schema do modelo não é alterado.
    """
    schema = copy.deepcopy(model.model_json_schema())
    _make_strict(schema)
    return schema


def _make_strict(node: Any) -> None:
    """Aplica as regras do modo estrito a um nó do schema e a todos os nós abaixo dele, no lugar.

    Uma propriedade opcional que ainda não aceita null vira `anyOf: [propriedade, null]`, e a
    `description` sobe para o `anyOf`. Também percorre `$defs` e `definitions`.

    Args:
        node: Nó do schema (dicionário, lista ou valor simples; valores simples são ignorados).
    """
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
    """Diz se a propriedade já aceita null (pelo `type` ou por uma opção do `anyOf`)."""
    if prop.get("type") == "null":
        return True
    return any(isinstance(o, dict) and o.get("type") == "null" for o in prop.get("anyOf", []))


def response_format_for(schema: type[BaseModel]) -> dict:
    """Monta o `response_format` de saída estruturada estrita, com o nome da classe como nome do schema."""
    return {
        "type": "json_schema",
        "json_schema": {"name": schema.__name__, "schema": openai_strict_schema(schema), "strict": True},
    }


# ---------------------------------------------------------------------------
# Utilitários de mensagem
# ---------------------------------------------------------------------------


def to_messages(messages: list[BaseMessage | dict]) -> list[BaseMessage]:
    """Converte a lista de entrada em mensagens do LangChain, na mesma ordem.

    Args:
        messages: Mensagens do LangChain (passam como estão) ou dicionários
            `{"role", "content"}`. `role` "system" vira SystemMessage, "assistant" vira
            AIMessage e qualquer outro valor vira HumanMessage.

    Returns:
        A lista de mensagens do LangChain.

    Raises:
        KeyError: Um dicionário não tem `role` ou `content`.
    """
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
    """Devolve só o texto da mensagem.

    Conteúdo em texto volta como está. Conteúdo em blocos volta com as strings e os blocos
    `text`/`output_text` juntos, sem separador; imagens e outros blocos são ignorados.
    """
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
    """Devolve as citações de URL de uma mensagem da Responses API da OpenAI (busca web).

    Returns:
        Uma entrada `{"url", "title"}` por anotação com URL, na ordem em que aparecem; sem
        título, o título é a própria URL. Lista vazia quando o conteúdo é texto simples.
    """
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
    """Valida o texto do modelo contra o schema e devolve a instância, ou None se não passar.

    Antes de validar, tira a cerca de código Markdown (três crases, com ou sem `json`) do começo
    e do fim do texto. Quando falha, registra um aviso com até 5 pares (caminho do campo, tipo do erro).

    Args:
        schema: Classe pydantic esperada.
        text: Texto da resposta do modelo.

    Returns:
        A instância de `schema`, ou None quando o JSON é inválido ou não segue o schema.
    """
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return schema.model_validate_json(cleaned)
    except (ValidationError, ValueError) as exc:
        # Só caminhos de campo e tipos de erro: str(exc) copiaria a saída do modelo para o log.
        if isinstance(exc, ValidationError):
            detail = [(".".join(map(str, e["loc"])) or "<root>", e["type"])
                      for e in exc.errors(include_input=False, include_url=False)][:5]
        else:
            detail = type(exc).__name__
        log.warning("structured output did not match %s: %s", schema.__name__, detail)
        return None


def _token_counts(msg: AIMessage) -> tuple[int, int, int]:
    """Lê o uso de tokens dos metadados do LangChain.

    Returns:
        Tupla (tokens de entrada, tokens de saída, tokens de entrada servidos do cache).
        Valor ausente vira 0.
    """
    usage = dict(msg.usage_metadata or {})
    details = usage.get("input_token_details") or {}
    return usage.get("input_tokens") or 0, usage.get("output_tokens") or 0, details.get("cache_read") or 0


class _StreamStarted(Exception):
    """Um modelo falhou depois de já ter mandado texto pelo `on_delta`: a cascata para ali."""


# ---------------------------------------------------------------------------
# call_model
# ---------------------------------------------------------------------------


class LLM:
    """Junta configurações, provedor e preços; é o objeto por trás de `call_model` e `embed_texts`.

    Attributes:
        settings: Configurações (cascatas, ESTIMATE_OUTPUT_TOKENS).
        provider: OpenAIProvider ou FakeProvider.
        prices: Tabela de preços usada em toda chamada.
    """

    def __init__(self, settings: Settings, provider: ModelProvider, prices: Prices):
        """Guarda as três dependências."""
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
        """Chama a cascata do papel e devolve a primeira resposta que deu certo.

        Tenta os modelos na ordem; qualquer exceção passa para o próximo, exceto BudgetExceeded
        (sobe na hora) e falha no meio de um streaming que já mandou texto (a cascata para, e
        o erro final é ModelUnavailableError). Com `ledger`, antes de chamar estima o custo
        pelo modelo mais caro da cascata (tokens de entrada estimados por tamanho do texto e
        ESTIMATE_OUTPUT_TOKENS de saída) e, depois, registra a chamada no ledger. Sem `ledger`,
        só calcula o preço.

        Args:
            role: Papel do modelo (`router`, `answer` ou `web_search`).
            messages: Mensagens do LangChain ou dicionários `{"role", "content"}`.
            schema: Classe pydantic da saída estruturada; o resultado validado vai em `parsed`.
                Com `schema`, não há streaming.
            tools: Esquemas de ferramentas de função que o modelo pode chamar.
            tool_choice: Repassado ao provedor junto com as ferramentas (por exemplo
                `"required"` ou `"none"`); só tem efeito quando há ferramentas.
            builtin_tools: Ferramentas do próprio provedor, como `{"type": "web_search"}`;
                vão antes de `tools` na lista.
            on_delta: Função que recebe cada pedaço de texto assim que chega. Ignorada quando
                há `schema`.
            ledger: Livro de custo do turno. Sem ele, não há teto nem registro.

        Returns:
            O ModelResult da resposta, com texto, chamadas de ferramenta, tokens e custo.

        Raises:
            BudgetExceeded: Com `ledger`, a estimativa passaria do orçamento.
            ModelUnavailableError: Todos os modelos da cascata falharam.
            ModelConfigError: Falta OPENAI_API_KEY ou a cascata está mal escrita.
            LookupError: O papel não existe em `Settings.cascade_for`.
        """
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
            except Exception as exc:  # tenta o próximo modelo da cascata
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
        """Lê a resposta em pedaços, repassa cada texto ao `on_delta` e devolve a mensagem inteira.

        Args:
            runnable: Modelo já com ferramentas e opções ligadas.
            msgs: Mensagens do LangChain.
            config: Configuração do LangChain (nome da execução).
            on_delta: Função que recebe cada pedaço de texto não vazio.

        Returns:
            A soma de todos os pedaços como AIMessage; mensagem vazia se não veio nenhum pedaço.

        Raises:
            _StreamStarted: O modelo falhou depois de já ter mandado algum texto.
            Exception: A falha original do modelo, quando ainda não tinha mandado texto.
        """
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
        """Gera os embeddings dos textos com o primeiro modelo de MODEL_EMBEDDINGS (sem cascata).

        Args:
            texts: Textos a transformar em vetores.
            ledger: Livro de custo; com ele, confere o orçamento antes e registra a chamada
                depois, com os tokens estimados pelo tamanho dos textos.

        Returns:
            Um vetor por texto, na mesma ordem de `texts`.

        Raises:
            BudgetExceeded: Com `ledger`, o custo estimado passaria do orçamento.
            ModelConfigError: Falta OPENAI_API_KEY ou a cascata está mal escrita.
        """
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
    """Monta o LLM do app: com o provedor falso se LLM_FAKE=1 ou se houver roteiro, senão o da OpenAI.

    Args:
        settings: Configurações do app.
        prices: Tabela de preços; sem ela, lê prices.yaml.
        script: Roteiro de respostas dos testes; passar um roteiro liga o provedor falso.

    Returns:
        O LLM pronto para `set_llm`.
    """
    prices = prices or Prices.load()
    use_fake = settings.llm_fake or script is not None
    provider: ModelProvider = FakeProvider(settings, script) if use_fake else OpenAIProvider(settings)
    return LLM(settings, provider, prices)


# Instância única do módulo, definida por create_app(). O resto do código usa as funções abaixo.
_current: LLM | None = None


def set_llm(llm: LLM) -> None:
    """Define o LLM que `call_model` e `embed_texts` usam (create_app chama no boot)."""
    global _current
    _current = llm


def get_llm() -> LLM:
    """Devolve o LLM definido por `set_llm`.

    Raises:
        RuntimeError: `set_llm` ainda não foi chamado.
    """
    if _current is None:
        raise RuntimeError("LLM not configured: call set_llm() (create_app does it)")
    return _current


async def call_model(role: str, messages: list[BaseMessage | dict], **kwargs) -> ModelResult:
    """Ponto de entrada único para modelos de chat; devolve o ModelResult de `LLM.call`.

    Os argumentos nomeados e as exceções são os de `LLM.call`.

    Raises:
        RuntimeError: `set_llm` ainda não foi chamado.
    """
    return await get_llm().call(role, messages, **kwargs)


async def embed_texts(texts: list[str], ledger: CostLedger | None = None) -> list[list[float]]:
    """Ponto de entrada único para embeddings; devolve um vetor por texto, na ordem.

    Usa MODEL_EMBEDDINGS; com LLM_FAKE=1, os vetores são os de `fake_embedding`. Os argumentos
    e as exceções são os de `LLM.embed`.
    """
    return await get_llm().embed(texts, ledger)
