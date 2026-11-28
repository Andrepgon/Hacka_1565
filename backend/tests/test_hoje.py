"""Tela Hoje: servida em /hoje, com selo SIMULADO, e todo endereço de API que ela lê existe e responde."""

import re
from pathlib import Path

PAGINA = Path(__file__).resolve().parents[1] / "app" / "static" / "hoje.html"


async def test_tela_hoje_e_servida(make_client):
    client, _ = make_client()
    r = await client.get("/hoje")
    assert r.status_code == 200 and "<h1>Hoje</h1>" in r.text and "SIMULADO" in r.text
    assert "ao vivo" not in r.text.lower()


async def test_cada_endereco_de_leitura_da_tela_responde(make_client):
    client, _ = make_client()
    lidos = set(re.findall(r'api\("(/api/[^"]+)"\)', PAGINA.read_text(encoding="utf-8")))
    assert {"/api/pos-dado/painel", "/api/pos-dado/fila", "/api/pre-dado/ocorrencias"} <= lidos
    for caminho in sorted(lidos):
        r = await client.get(caminho)
        assert r.status_code == 200, caminho


async def test_numeros_da_tela_saem_da_api_depois_de_um_dia(make_client):
    client, _ = make_client()
    r = await client.post("/api/pos-dado/dia", json={"viagens": 4, "seed": 7, "enderecos": False})
    assert r.status_code == 200
    painel = (await client.get("/api/pos-dado/painel")).json()
    fila = (await client.get("/api/pos-dado/fila")).json()
    assert painel["fila_operador"] == fila["total"]  # o número "Esperam a sua confirmação" bate com a lista
    ocs = (await client.get("/api/pre-dado/ocorrencias")).json()["ocorrencias"]
    assert all(o["primeira_vez_em"] and o["ultima_vez_em"] for o in ocs)  # base dos "dias simulados"


def test_site_do_vercel_tem_a_aba_hoje():
    """A aba Hoje já sumiu uma vez numa edição do site: o template e o HTML publicado precisam tê-la."""
    site = Path(__file__).resolve().parents[2] / "V1_Site" / "site"
    for nome in ("template.html", "olho_na_pista.html"):
        html = (site / nome).read_text(encoding="utf-8")
        assert 'data-v="hoje"' in html and 'data-src="/hoje?embed=1"' in html, nome
    assert '"source": "/hoje"' in (site / "vercel.json").read_text(encoding="utf-8")
