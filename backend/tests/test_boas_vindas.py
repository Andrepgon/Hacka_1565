"""Boas-vindas: the page is served, says it is an illustration and never claims to be live (offline)."""

from pathlib import Path

PAGINA = Path(__file__).parent.parent / "app" / "static" / "boas-vindas.html"


async def test_boas_vindas_e_servida(make_client):
    client, _ = make_client()
    r = await client.get("/boas-vindas")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "Ilustração" in r.text and "SIMULADO" in r.text
    assert "GTFS da SMTR" in r.text
    assert "ao vivo" not in r.text.lower()
    assert "Ver o dia de hoje" in r.text


def test_site_do_vercel_abre_na_aba_boas_vindas():
    """The Vercel site shows the page as its first tab (an iframe on /boas-vindas?embed=1) and opens on it."""
    site = Path(__file__).resolve().parents[2] / "V1_Site" / "site"
    for nome in ("template.html", "olho_na_pista.html"):
        html = (site / nome).read_text(encoding="utf-8")
        assert 'data-v="boas"' in html and 'data-src="/boas-vindas?embed=1"' in html, nome
        assert html.index('data-v="boas"') < html.index('data-v="hoje"'), nome  # first tab of the bar
        assert "trocar('boas'),0)" in html, nome  # the tab the site opens on
    vercel = (site / "vercel.json").read_text(encoding="utf-8")
    assert '"source": "/boas-vindas"' in vercel and '"redirects"' not in vercel  # a tab, not the root
    assert "window.parent.ir" in PAGINA.read_text(encoding="utf-8")  # the last button switches the site's tab


def test_boas_vindas_e_um_arquivo_so():
    html = PAGINA.read_text(encoding="utf-8")
    assert "<script src" not in html and "<link" not in html  # no library, no font, no build
    assert "{{" not in html  # nothing left over from the design canvas
    assert 'const DESTINO_APP = "/hoje"' in html
    for valor in ('"normal"', '"em_construcao"', '"fora"'):
        assert valor in html  # the three states of the routes beat
    for n in range(1, 7):
        assert f'class="batida b{n}"' in html  # the six beats
