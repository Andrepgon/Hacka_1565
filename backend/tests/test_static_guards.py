"""Testa por leitura do código (AST, sem rodar imports) regras do docs/CONTRATO.md.

Regra: toda chamada a LLM passa por app.llm.call_model, então só app/llm.py pode importar o
SDK de um provedor (openai, langchain_openai).
"""

import ast
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"
PROVIDER_SDKS = {"openai", "langchain_openai"}
# Caminhos relativos a app/.
ALLOWED = {"llm.py"}


def provider_imports(path: Path) -> list[str]:
    """Devolve os módulos de SDK de provedor importados em qualquer lugar do arquivo (no topo ou dentro de funções).

    Imports relativos (``from . import x``) não contam.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module]
        else:
            continue
        found += [n for n in names if n.split(".")[0] in PROVIDER_SDKS]
    return found


def test_only_llm_py_imports_provider_sdks():
    """Garante que nenhum arquivo de app/ fora de app/llm.py importa o SDK de um provedor de LLM."""
    offenders = {}
    for path in sorted(APP_DIR.rglob("*.py")):
        rel = path.relative_to(APP_DIR).as_posix()
        if rel in ALLOWED:
            continue
        if found := provider_imports(path):
            offenders[rel] = found
    assert not offenders, f"provider SDK imported outside app/llm.py (use call_model): {offenders}"


def test_guard_sees_the_sdk_import_in_llm_py():
    """Garante que o leitor de imports enxerga o import do SDK em app/llm.py.

    Se este teste falha, o leitor está quebrado e o teste anterior passaria pelo motivo errado.
    """
    assert "langchain_openai" in provider_imports(APP_DIR / "llm.py")
