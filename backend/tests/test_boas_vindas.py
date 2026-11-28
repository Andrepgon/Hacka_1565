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


def test_boas_vindas_e_um_arquivo_so():
    html = PAGINA.read_text(encoding="utf-8")
    assert "window.parent.ir" in html  # inside the site (?embed=1) the last button switches the site's tab
    assert "<script src" not in html and "<link" not in html  # no library, no font, no build
    assert "{{" not in html  # nothing left over from the design canvas
    assert 'const DESTINO_APP = "/hoje"' in html
    for valor in ('"normal"', '"em_construcao"', '"fora"'):
        assert valor in html  # the three states of the routes beat
    for n in range(1, 7):
        assert f'class="batida b{n}"' in html  # the six beats
