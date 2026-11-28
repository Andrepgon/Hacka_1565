"""Static guards: rules of CONTRATO.md checked by reading the code (ast), no imports run.

Rule 1: every LLM call goes through app.llm.call_model, so only app/llm.py may
import a provider SDK.
"""

import ast
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"
PROVIDER_SDKS = {"openai", "langchain_openai"}
ALLOWED = {"llm.py"}  # paths relative to app/


def provider_imports(path: Path) -> list[str]:
    """Provider SDK modules imported anywhere in the file (top level or inside functions)."""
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
    offenders = {}
    for path in sorted(APP_DIR.rglob("*.py")):
        rel = path.relative_to(APP_DIR).as_posix()
        if rel in ALLOWED:
            continue
        if found := provider_imports(path):
            offenders[rel] = found
    assert not offenders, f"provider SDK imported outside app/llm.py (use call_model): {offenders}"


def test_guard_sees_the_sdk_import_in_llm_py():
    """If this fails, the scanner above is broken (it would pass for the wrong reason)."""
    assert "langchain_openai" in provider_imports(APP_DIR / "llm.py")
