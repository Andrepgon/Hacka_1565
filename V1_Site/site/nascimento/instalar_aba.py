"""Instala a aba "Como nasce o dado" no site (template.html e olho_na_pista.html).

A aba mostra a cena desta pasta (index.html) dentro do site, num quadro, logo antes da aba "Na rua":
primeiro o dado nasce, depois uma pessoa confere. O script só acrescenta quatro trechos, não mexe nas
outras abas e pode rodar quantas vezes for preciso. Rode de novo se o site for regerado (build.py)
ou se a aba sumir num outro commit:

    python nascimento/instalar_aba.py        (na pasta V1_Site/site)
"""

from pathlib import Path

SITE = Path(__file__).resolve().parents[1]

BOTAO = (
    '<button class="tab" data-v="nasce" data-tip="Como nasce o dado" aria-label="Como nasce o dado" '
    'onclick="ir(\'nasce\')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/>'
    '<path d="M10 8.5l6 3.5-6 3.5z"/></svg></button>\n    '
)
SECAO = (
    '<section class="view hide" id="nasce"><iframe id="nasceFrame" title="Como nasce o dado" '
    'data-src="nascimento/index.html" allow="autoplay; fullscreen"></iframe></section>\n    '
)
TROCA = (
    "$('nasce').classList.toggle('hide',v!=='nasce');"
    "if(v==='nasce'){const f=$('nasceFrame');if(!f.getAttribute('src'))f.src=f.dataset.src;f.focus()}\n  "
)
CSS = "\n#nasce iframe{width:100%;height:100%;border:0;display:block;background:#0d0d0d}"

# (âncora que já existe no site, texto novo, onde entra)
TRECHOS = [
    ('<button class="tab" data-v="dado"', BOTAO, "antes"),
    ('<section class="view hide" id="dado">', SECAO, "antes"),
    ("function trocar(v){", TROCA, "depois"),
    (".view{position:absolute;inset:0}", CSS, "depois"),
]


def instalar(arquivo: Path) -> str:
    """Acrescenta os quatro trechos de TRECHOS num HTML do site e devolve o que fez, em texto curto.

    Não faz nada se o arquivo já tem `id="nasce"`. Antes de mexer, confere que cada âncora aparece
    exatamente uma vez; depois põe cada trecho antes ou depois da sua âncora e grava o arquivo em
    UTF-8, mantendo os fins de linha.

    Args:
        arquivo: template.html ou olho_na_pista.html.

    Returns:
        "já tinha a aba" ou "aba instalada".

    Raises:
        SystemExit: alguma âncora não aparece ou aparece mais de uma vez (o arquivo não é alterado).
    """
    html = arquivo.read_bytes().decode("utf-8")  # bytes: preserva os fins de linha do arquivo
    if 'id="nasce"' in html:
        return "já tinha a aba"
    for ancora, _, _ in TRECHOS:
        if html.count(ancora) != 1:
            raise SystemExit(f"{arquivo.name}: esperava achar 1 vez o trecho {ancora!r}, achei {html.count(ancora)}. "
                             "O site mudou; ajuste as âncoras em instalar_aba.py.")
    for ancora, novo, onde in TRECHOS:
        html = html.replace(ancora, ancora + novo if onde == "depois" else novo + ancora)
    arquivo.write_bytes(html.encode("utf-8"))
    return "aba instalada"


if __name__ == "__main__":
    import io
    import sys

    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    for nome in ("template.html", "olho_na_pista.html"):
        print(f"{nome}: {instalar(SITE / nome)}")
