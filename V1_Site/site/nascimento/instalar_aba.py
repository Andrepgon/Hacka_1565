"""Instala a aba "Como nasce o dado" no site V1 (template.html e olho_na_pista.html).

A aba mostra a cena desta pasta (index.html) dentro do site, num quadro. O script só acrescenta
quatro trechos e pode rodar quantas vezes for preciso: se a aba já existe, não faz nada.
Rode de novo sempre que o site for regerado (build.py) ou trocado por um zip novo:

    python nascimento/instalar_aba.py        (na pasta V1_Site/site)
"""

from pathlib import Path

SITE = Path(__file__).resolve().parents[1]

BOTAO = (
    '\n    <button class="tab" data-v="dado" data-tip="Como nasce o dado" onclick="ir(\'dado\')">'
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round"><path d="M2 12h4l3-8 5 16 3-8h5"/></svg></button>'
)
SECAO = (
    '<!-- COMO NASCE O DADO: a cena de nascimento/ dentro do site -->\n'
    '    <section class="view hide" id="dado"><iframe id="cena" title="Como nasce o dado" '
    'data-src="nascimento/index.html" allow="autoplay; fullscreen"></iframe></section>\n\n    '
)
TROCA = (
    "$('dado').classList.toggle('hide',v!=='dado');"
    "if(v==='dado'){const f=$('cena');if(!f.getAttribute('src'))f.src=f.dataset.src;f.focus()}"
)
CSS = "\n#dado iframe{width:100%;height:100%;border:0;display:block;background:#0d0d0d}"

# (âncora que já existe no site, texto novo, onde entra)
TRECHOS = [
    ('<path d="M9 3v15M15 6v15"/></svg></button>', BOTAO, "depois"),
    ("<!-- MAPA / GRÁFICOS -->", SECAO, "antes"),
    ("$('mapa').classList.toggle('hide',v!=='mapa');", TROCA, "depois"),
    (".view{position:absolute;inset:0}", CSS, "depois"),
]


def instalar(arquivo: Path) -> str:
    html = arquivo.read_text(encoding="utf-8")
    if 'id="dado"' in html:
        return "já tinha a aba"
    for ancora, _, _ in TRECHOS:
        if html.count(ancora) != 1:
            raise SystemExit(f"{arquivo.name}: esperava achar 1 vez o trecho {ancora!r}, achei {html.count(ancora)}. "
                             "O site mudou; ajuste as âncoras em instalar_aba.py.")
    for ancora, novo, onde in TRECHOS:
        html = html.replace(ancora, ancora + novo if onde == "depois" else novo + ancora)
    arquivo.write_text(html, encoding="utf-8", newline="")
    return "aba instalada"


if __name__ == "__main__":
    import io
    import sys

    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    for nome in ("template.html", "olho_na_pista.html"):
        print(f"{nome}: {instalar(SITE / nome)}")
