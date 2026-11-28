# V1_Site: site do Vercel e o legado que gera o mapa

Site publicado no Vercel (https://hacka1565-site.vercel.app/), a vitrine das telas do produto. As abas Boas-vindas, Hoje e
Rotas vêm do backend no Railway; Na rua mostra o que os ônibus sentiram (pré-dado); Chamados mostra a fila do pós-dado
e os chamados do 1746 SIMULADO. O mapa da aba Chamados tem 100 mil ocorrências **SINTÉTICAS** do MVP v0.

| Arquivo | O que faz |
|---|---|
| `site/` | Fonte única do site do Vercel. Ver [site/README.md](site/README.md) |
| `mvp1746/` | **Legado:** MVP v0 de outro produto (triagem do 1746 pelo WhatsApp). Só os geradores do mapa e `static/vendor` ainda servem ao site. Ver [mvp1746/README.md](mvp1746/README.md) |

## Abrir o site no computador

```bash
cd V1_Site/site
python servir.py        # abre http://localhost:8000/olho_na_pista.html
```

- **Mapa:** fundo da MapTiler. Antes do `servir.py`, defina `MAPTILER_API_KEY` (PowerShell: `$env:MAPTILER_API_KEY="..."`).
  Sem chave, o fundo fica neutro e só a camada Satélite (Esri) funciona.
- **Ao vivo:** o `servir.py` repassa, só para leitura, `GET /api/ao-vivo/*` ao pré-dado do Railway (mude com `RAILWAY_URL`).
  Aberto direto do arquivo, essa camada não aparece.
- Não há tela de login: a página entra direto. A aba de chat saiu do menu (commit `4412696`).
- Pelo `servir.py`, as abas que dependem do backend (Chamados, Hoje, Rotas, Boas-vindas) e a revisão da Na rua não
  funcionam. Para a aba Chamados com o backend local, use `site/dev_local.py` (ver [site/README.md](site/README.md)).

**Os 100 mil pontos do mapa são SINTÉTICOS** (simulados), com posição aproximada e órgão e score aproximados do
catálogo do MVP v0, não de `app.protocolos`. O que é real e o que é simulado: `Olho na Pista/Dados/O que é real e o que é simulado.md`.

## Regerar o mapa (base1746.db, que não está no git)

```bash
cd V1_Site/mvp1746
pip install -r requirements.txt global-land-mask   # corrigir_mar.py precisa de global-land-mask
mkdir data                    # os geradores exportam CSV em data/ e param com erro se a pasta não existir
python gerar_base.py          # 250 mil chamados SINTÉTICOS -> base1746.db
python gerar_ocorrencias.py   # 100 mil linhas da tabela ocorrencias (simulado = true)
python corrigir_mar.py        # leva para a terra os pontos que caíram no mar
cd ../site && python build.py # gera olho_na_pista.html
```
