"""Prompts versionados do chat do template; cada prompt é um arquivo .md ao lado deste módulo.

Arquivos: `router.md`, `agent.md`, `answer.md`, `scope.md` e `summary.md`. São textos genéricos
da base (o escopo padrão é "assistente geral") e não falam do Olho na Pista.

`PROMPT_VERSION` vai salvo no `meta` de cada resposta do assistente (`turn.py`), para saber qual
versão dos prompts produziu cada resposta. A regra da base é aumentá-lo a cada mudança em um .md.

Os campos a preencher são escritos `{{nome}}`; `render()` falha se faltar algum.
"""

import re
from functools import cache
from pathlib import Path

PROMPT_VERSION = "1"
PROMPTS_DIR = Path(__file__).parent
_PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")


@cache
def load(name: str) -> str:
    """Lê `<name>.md` desta pasta e devolve o texto sem espaços nas pontas; cada arquivo é lido uma vez por processo.

    Args:
        name: Nome do prompt, sem a extensão (ex.: `router`).

    Raises:
        FileNotFoundError: Não existe `<name>.md` nesta pasta.
    """
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8").strip()


def render(name: str, **values: object) -> str:
    """Devolve o prompt `name` com cada `{{chave}}` trocado por `str(values[chave])`.

    Valores que o prompt não usa são ignorados.

    Args:
        name: Nome do prompt, sem a extensão.
        **values: Valor de cada campo do prompt.

    Raises:
        KeyError: O prompt tem um campo sem valor em `values`.
        FileNotFoundError: O prompt não existe.
    """
    def fill(match: re.Match) -> str:
        """Devolve o valor do campo encontrado pela expressão regular, como texto.

        Raises:
            KeyError: O campo não está em `values`.
        """
        key = match.group(1)
        if key not in values:
            raise KeyError(f"prompt {name!r} needs {{{{{key}}}}}")
        return str(values[key])

    return _PLACEHOLDER.sub(fill, load(name))
