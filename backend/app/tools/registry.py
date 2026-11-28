"""Registro de ferramentas do chat do template: `@tool` transforma uma função assíncrona numa ferramenta da OpenAI.

    class WeatherArgs(BaseModel):
        city: str = Field(description="Nome da cidade")

    @tool(description="Previsão do tempo para uma cidade.")
    async def weather(args: WeatherArgs, ctx: ToolContext) -> ToolResult:
        ...

A descrição e os campos pydantic SÃO o prompt da ferramenta: são escritos para o modelo (quando
usar, o que cada campo significa, o que volta). O schema vai em modo estrito
(`llm.openai_strict_schema`).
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

# Limite de caracteres do `for_model` de uma ferramenta: protege a janela de contexto do modelo
# de saídas enormes. O excesso é cortado por run_tool.
MAX_MODEL_CHARS = 12_000

ToolFn = Callable[[BaseModel, ToolContext], Awaitable[ToolResult]]


@dataclass
class ToolSpec:
    """Uma ferramenta registrada.

    Attributes:
        name: Nome que o modelo usa para chamar a ferramenta.
        description: Texto que o modelo lê para decidir quando usá-la.
        args_model: Classe pydantic dos argumentos.
        fn: A função assíncrona `(args, ctx) -> ToolResult`.
    """

    name: str
    description: str
    args_model: type[BaseModel]
    fn: ToolFn

    def openai_schema(self) -> dict:
        """Devolve a ferramenta no formato `function` da OpenAI, com o schema estrito dos argumentos."""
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
    """Devolve um decorador que registra a função em `REGISTRY` como ferramenta.

    Args:
        description: Texto da ferramenta para o modelo (espaços nas pontas são tirados).
        name: Nome da ferramenta; sem ele, usa o nome da função. Um nome repetido substitui o
            registro anterior.
    """
    def register(fn: ToolFn) -> ToolFn:
        """Registra `fn` e a devolve sem alteração.

        Raises:
            TypeError: A função não é assíncrona ou o primeiro parâmetro não é um modelo pydantic.
                Como o decorador roda no import, o erro aparece no boot.
        """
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
    """Tira a ferramenta do registro, se existir; só os testes usam."""
    REGISTRY.pop(name, None)


def openai_tools(names: list[str] | None = None) -> list[dict]:
    """Devolve os schemas OpenAI das ferramentas pedidas.

    Args:
        names: Nomes a oferecer, na ordem desejada; nomes não registrados são ignorados.
            None devolve todas, na ordem de registro.

    Returns:
        Lista de schemas; vazia se nenhuma ferramenta corresponder.
    """
    specs = REGISTRY.values() if names is None else [REGISTRY[n] for n in names if n in REGISTRY]
    return [s.openai_schema() for s in specs]


async def run_tool(name: str, raw_args: dict, ctx: ToolContext) -> ToolResult:
    """Valida os argumentos, roda a ferramenta com tempo máximo e devolve o resultado, sem levantar erro.

    Os erros voltam ao modelo como `ToolResult` com status `error`: ferramenta desconhecida,
    argumentos inválidos, tempo esgotado (TOOL_TIMEOUT_S) ou exceção da ferramenta (só o nome do
    tipo vai ao modelo; a pilha vai ao log). Um `for_model` maior que `MAX_MODEL_CHARS` é cortado,
    com um aviso do tamanho original.

    Args:
        name: Nome da ferramenta pedida pelo modelo.
        raw_args: Argumentos como o modelo mandou.
        ctx: Contexto do turno.

    Returns:
        O resultado da ferramenta ou o resultado de erro.

    Raises:
        BudgetExceeded: A única exceção que passa: ela interrompe o turno inteiro (recusa "budget").
    """
    spec = REGISTRY.get(name)
    if spec is None:
        return ToolResult.error(f"ferramenta desconhecida: {name}")
    # O modo estrito manda null nos campos opcionais: tirá-los deixa valer o padrão do pydantic.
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
