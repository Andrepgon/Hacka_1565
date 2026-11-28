"""Versioned prompts. Each prompt is a .md file next to this module.

Bump PROMPT_VERSION whenever any .md changes: it is saved with every answer
(message meta), so you can tell which prompt produced what.

Placeholders use {{name}}; render() fails loudly if one is left unfilled.
"""

import re
from functools import cache
from pathlib import Path

PROMPT_VERSION = "1"
PROMPTS_DIR = Path(__file__).parent
_PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")


@cache
def load(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8").strip()


def render(name: str, **values: object) -> str:
    def fill(match: re.Match) -> str:
        key = match.group(1)
        if key not in values:
            raise KeyError(f"prompt {name!r} needs {{{{{key}}}}}")
        return str(values[key])

    return _PLACEHOLDER.sub(fill, load(name))
