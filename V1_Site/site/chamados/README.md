# chamados: tela Chamados (pós-dado)

Tela do pós-dado no site: a fila de ocorrências que o agente de julgamento mandou o operador confirmar, os chamados do
1746 SIMULADO que ele abriu e as decisões dele. É aqui que se vê o fluxo depois da tabela `ocorrencias`: julgamento,
chamado aberto, baixa da equipe e verificação pelos ônibus (fechar ou reabrir).

| Arquivo | O que faz |
|---|---|
| `index.html` | A tela inteira (HTML, CSS e JS sem build). Lê painel, fila, chamados e decisões do pós-dado e as ocorrências do pré-dado; manda as ações do operador e da equipe ao backend |
| `fotos/*.jpg` | Nove fotos **ilustrativas** do Wikimedia Commons (buraco, árvore, entulho, lixo, mato, poste, bueiro, alagamento, tampão). Não são do local: a tela diz isso e dá o crédito. Entram quando a ocorrência não tem imagem da câmera (SIMULADA) |

## Quem usa

- Vercel: `/chamados` (rewrite para `chamados/index.html`) e o iframe da aba Chamados de `template.html`
  (`chamados/index.html?embed=1`, que esconde o topo e os botões da demonstração; o cartão do mapa repete esses botões).
- Chamadas, na mesma origem (o `vercel.json` repassa ao Railway): `GET /api/pos-dado/painel`, `/fila`, `/chamados`,
  `/chamados/{id}`, `/decisoes`; `POST /api/pos-dado/dia` (rodar um dia de ônibus), `/reiniciar`,
  `/decisoes/{id}/confirmar|rejeitar` (operador) e `/chamados/{id}/baixa` (reparo bem feito ou malfeito);
  `GET /api/pre-dado/ocorrencias`; e `GET /api/observacao?foto=...` (função de [../api/](../api/README.md)).
- `?api=URL` troca o backend. Filtro, órgão e chamado aberto ficam no `#hash` da URL.

Não confunda com `/chamados` do Railway, que serve outra página: a tela do operador do backend
(`backend/app/pos_dado/static/operador.html`).

## Rodar

```bash
cd backend && LLM_FAKE=1 uv run uvicorn app.main:app --port 8000   # terminal 1
cd V1_Site/site && python dev_local.py                            # terminal 2: http://localhost:3000/chamados/
```

Sem a função do Vercel, a observação da foto não aparece no local. Regras de decisão (faixas de score, travas):
`Olho na Pista/Pós-dado/Estado do código do pós-dado.md`.
