"""Testa a tela Hoje: servida em /hoje, com selo SIMULADO, e todo endereço de API que ela lê existe e responde."""

import re
from pathlib import Path

PAGINA = Path(__file__).resolve().parents[1] / "app" / "static" / "hoje.html"


async def test_tela_hoje_e_servida(make_client):
    """Garante que /hoje responde 200 com o título Hoje e o selo SIMULADO, sem dizer "ao vivo"."""
    client, _ = make_client()
    r = await client.get("/hoje")
    assert r.status_code == 200 and "<h1>Hoje</h1>" in r.text and "SIMULADO" in r.text
    assert "ao vivo" not in r.text.lower()


async def test_cada_endereco_de_leitura_da_tela_responde(make_client):
    """Garante que todo endereço lido por ``api("/api/...")`` em hoje.html responde 200, e que entre eles estão o painel, a fila e as ocorrências."""
    client, _ = make_client()
    lidos = set(re.findall(r'api\("(/api/[^"]+)"\)', PAGINA.read_text(encoding="utf-8")))
    assert {"/api/pos-dado/painel", "/api/pos-dado/fila", "/api/pre-dado/ocorrencias"} <= lidos
    for caminho in sorted(lidos):
        r = await client.get(caminho)
        assert r.status_code == 200, caminho


async def test_numeros_da_tela_saem_da_api_depois_de_um_dia(make_client):
    """Garante que, depois de um dia simulado, o número da fila do operador no painel é igual ao total da fila e que toda ocorrência tem primeira e última vez preenchidas."""
    client, _ = make_client()
    r = await client.post("/api/pos-dado/dia", json={"viagens": 4, "seed": 7, "enderecos": False})
    assert r.status_code == 200
    painel = (await client.get("/api/pos-dado/painel")).json()
    fila = (await client.get("/api/pos-dado/fila")).json()
    # O número "Esperam a sua confirmação" bate com a lista.
    assert painel["fila_operador"] == fila["total"]
    ocs = (await client.get("/api/pre-dado/ocorrencias")).json()["ocorrencias"]
    # Base dos "dias simulados" mostrados na tela.
    assert all(o["primeira_vez_em"] and o["ultima_vez_em"] for o in ocs)
