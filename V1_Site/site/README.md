# site: o site do Vercel

Fonte única do site https://hacka1565-site.vercel.app/ (não regenere a partir de zips). O Vercel publica esta pasta a
partir da `main`. As telas do pré-dado (Na rua) e do pós-dado (Chamados) moram aqui; Boas-vindas, Hoje e Rotas são
páginas do backend no Railway que o site abre em iframe.

| Arquivo | O que faz |
|---|---|
| `template.html` | Fonte do site: CSS, abas e o JS do mapa, filtros, fichas, camada ao vivo e gráficos. Tem código morto do chat e do login |
| `build.py` | Gera `olho_na_pista.html` a partir de `template.html`: troca os marcadores `/*DATA*/`, `/*LEAFLET_JS*/` etc. pelos dados de `../mvp1746/base1746.db` e pelas bibliotecas de `../mvp1746/static/vendor/` |
| `olho_na_pista.html` | **Gerado pelo `build.py`, não edite à mão.** É a raiz do Vercel (`/`). Leva embutidos os 100 mil pontos SINTÉTICOS |
| `logo.png` | Logo usado pelo site (ícone da aba e cabeçalho) |
| `logo.b64`, `land_dots.json` | Lidos pelo `build.py`, que quebra sem eles; o template não tem mais os marcadores `/*LOGO*/` e `/*LAND*/`, então não entram na página |
| `logo.svg` | Logo em SVG; nenhuma página usa |
| `vercel.json` | Rewrites do Vercel (abaixo) |
| `.vercelignore` | Tira do deploy o que o navegador não usa (`*.py`, `*.mjs`, `*.md`, `template.html`, `logo.b64`, `land_dots.json`) |
| `servir.py` | Servidor local (porta 8000): `/api/config`, `GET /api/ao-vivo/*` repassado ao Railway e um `/api/chat` morto |
| `dev_local.py` | Servidor local (porta 3000): repassa `/api/pos-dado/*` e `/api/pre-dado/*` ao backend local, para a aba Chamados |
| `api/` | Funções do Vercel. Ver [api/README.md](api/README.md) |
| `chamados/` | Tela Chamados (pós-dado). Ver [chamados/README.md](chamados/README.md) |
| `na-rua/` | Tela Na rua (pré-dado). Ver [na-rua/README.md](na-rua/README.md) |
| `nascimento/` | Replay do pré-dado, quadros e vídeos gerados por IA. Ver [nascimento/README.md](nascimento/README.md) |

**Build:** `python build.py` precisa de `../mvp1746/base1746.db`, que não está no git (o `.gitignore` pega `*.db`).
Sem ele o build falha. Como gerar a base: [../README.md](../README.md).

**O que o `vercel.json` repassa ao Railway** (`app-production-58520846.up.railway.app`, porque o Railway não libera CORS):

| No Vercel | No Railway |
|---|---|
| `/api/ao-vivo/ocorrencias`, `ocorrencias/:id`, `ocorrencias/:id/revisao`, `mundo`, `viagem`, `capturas/:id`, `eventos/:id`, `imagens/:arquivo` | `/api/pre-dado/...` (mesmo resto do caminho) |
| `/api/pre-dado/ocorrencias`, `/api/pre-dado/mundo` | iguais |
| `/api/pos-dado/:path*` | `/api/pos-dado/:path*` |
| `/api/rotas`, `/api/rotas/:path*` | iguais |
| `/boas-vindas`, `/hoje`, `/rotas` | páginas do backend |

Ficam no Vercel: `/` e `/site` (`olho_na_pista.html`), `/chamados` (`chamados/index.html`) e `/api/config`,
`/api/observacao`, `/api/chat` (funções de `api/`).

**Rodar local:** nenhum dos dois servidores reproduz o `vercel.json` inteiro. `servir.py` serve o mapa e a camada ao
vivo; `dev_local.py` (com `LLM_FAKE=1 uv run uvicorn app.main:app --port 8000` em `backend/`) serve a aba Chamados.
Telas e decisões: `Olho na Pista/Hackathon/Decisões de produto (telas e agentes).md`.
