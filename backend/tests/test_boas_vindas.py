"""Boas-vindas: the page is served as one file and is a looping illustration that never claims to be live (offline)."""

from pathlib import Path

PAGINA = Path(__file__).parent.parent / "app" / "static" / "boas-vindas.html"


async def test_boas_vindas_e_servida(make_client):
    client, _ = make_client()
    r = await client.get("/boas-vindas")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "GTFS da SMTR" in r.text  # what is real in the story is named
    assert "Simulado" in r.text  # the 1746 call in the story is still marked as simulated
    assert "ao vivo" not in r.text.lower()


def test_boas_vindas_e_um_arquivo_so():
    html = PAGINA.read_text(encoding="utf-8")
    assert "<script src" not in html and "<link" not in html  # no library, no font, no build
    assert "{{" not in html  # nothing left over from the design canvas
    for valor in ('"normal"', '"em_construcao"', '"fora"'):
        assert valor in html  # the three states of the routes beat
    for n in range(1, 7):
        assert f'class="batida b{n}"' in html  # the six beats
    assert 'class="batida b7"' not in html and "data-cta" not in html  # it loops; no closing screen, no way out
