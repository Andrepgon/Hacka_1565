"""Tool registry: `@tool` turns an async function into an OpenAI function tool.

    class WeatherArgs(BaseModel):
        city: str = Field(description="Nome da cidade")

    @tool(description="Previsão do tempo para uma cidade.")
    async def weather(args: WeatherArgs, ctx: ToolContext) -> ToolResult:
        ...

The description and the pydantic fields ARE the tool's prompt: write them for
the model (when to use, what each field means, what comes back).
"""

import asyncio
import inspect
import logging
from dataclasses import dataclass
from typing import Awaitable, Callable, get_type_hints

from pydantic import BaseModel, ValidationError

from app.cost import BudgetExceeded
from app.llm import openai_strict_schema
from app.tools.base import ToolContext, ToolResult

log = logging.getLogger(__name__)

MAX_MODEL_CHARS = 12_000  # protects the context window from huge tool outputs

ToolFn = Callable[[BaseModel, ToolContext], Awaitable[ToolResult]]


@dataclass
class ToolSpec:
    name: str
    description: str
    args_model: type[BaseModel]
    fn: ToolFn

    def openai_schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": openai_strict_schema(self.args_model),
                "strict": True,
            },
        }


REGISTRY: dict[str, ToolSpec] = {}


def tool(description: str, name: str | None = None) -> Callable[[ToolFn], ToolFn]:
    def register(fn: ToolFn) -> ToolFn:
        if not inspect.iscoroutinefunction(fn):
            raise TypeError(f"tool {fn.__name__} must be async")
        params = list(inspect.signature(fn).parameters)
        args_model = get_type_hints(fn).get(params[0]) if params else None
        if not (isinstance(args_model, type) and issubclass(args_model, BaseModel)):
            raise TypeError(f"tool {fn.__name__}: first parameter must be a pydantic model")
        spec = ToolSpec(name or fn.__name__, description.strip(), args_model, fn)
        REGISTRY[spec.name] = spec
        return fn

    return register


def unregister(name: str) -> None:
    REGISTRY.pop(name, None)


def openai_tools(names: list[str] | None = None) -> list[dict]:
    specs = REGISTRY.values() if names is None else [REGISTRY[n] for n in names if n in REGISTRY]
    return [s.openai_schema() for s in specs]


async def run_tool(name: str, raw_args: dict, ctx: ToolContext) -> ToolResult:
    """Validate args, run the tool with a timeout, never raise (errors go back to the model).

    The one exception is BudgetExceeded: it must abort the whole turn (refusal "budget").
    """
    spec = REGISTRY.get(name)
    if spec is None:
        return ToolResult.error(f"ferramenta desconhecida: {name}")
    # Strict mode sends null for optional fields: drop them so pydantic defaults apply.
    clean = {k: v for k, v in (raw_args or {}).items() if v is not None}
    try:
        args = spec.args_model.model_validate(clean)
    except ValidationError as exc:
        return ToolResult.error(f"argumentos inválidos para {name}: {exc.errors(include_url=False)}")
    timeout = ctx.settings.tool_timeout_s
    try:
        result = await asyncio.wait_for(spec.fn(args, ctx), timeout=timeout)
    except BudgetExceeded:
        raise
    except TimeoutError:
        log.warning("tool %s timed out after %ss", name, timeout)
        return ToolResult.error(
            f"{name} não respondeu em {timeout:g} s. Não responda de memória: diga ao usuário "
            "que a consulta não funcionou agora e sugira tentar de novo."
        )
    except Exception as exc:
        log.exception("tool %s failed", name)
        return ToolResult.error(f"{name} falhou: {type(exc).__name__}")
    if len(result.for_model) > MAX_MODEL_CHARS:
        cut = len(result.for_model)
        result.for_model = result.for_model[:MAX_MODEL_CHARS] + f"\n[... truncado: {cut} caracteres]"
    return result
