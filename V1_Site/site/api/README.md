# api: funções do Vercel

Funções Node do Vercel que o site estático precisa e o backend não oferece na mesma origem. A chave fica nas variáveis
do projeto no Vercel e nunca vai ao navegador. As duas que chamam a OpenAI chamam direto daqui, fora de
`app.llm.call_model` do backend (o site é estático e não tem o `app.llm`).

| Arquivo | O que faz |
|---|---|
| `config.js` | `GET /api/config`: devolve `{ maptiler_api_key }` (variável `MAPTILER_API_KEY`), sem cache. Faz no Vercel o papel do `/api/config` do `servir.py` |
| `observacao.js` | `GET /api/observacao?foto=<nome>`: observação curta (até 2 frases) do modelo da OpenAI sobre uma foto do próprio site. Só aceita o nome de uma foto ilustrativa de `/chamados/fotos/` ou de uma imagem do banco do pré-dado (`buraco_01`). Não sugere órgão nem prazo e não descreve pessoas nem placas. Fica um dia no cache |
| `chat.js` | `POST /api/chat`: chat do site pela OpenAI. **Morto:** a aba de chat saiu do menu (commit `4412696`) e nada chama a função, mas o Vercel ainda a publica |

## Quem usa

| Função | Chamada por |
|---|---|
| `config.js` | `template.html` (chave do mapa) e `na-rua/index.html` |
| `observacao.js` | `chamados/index.html`, nos detalhes de um item da fila |
| `chat.js` | ninguém |

Variáveis: `MAPTILER_API_KEY`, `OPENAI_API_KEY` (sem ela, `observacao` e `chat` respondem 204) e `OPENAI_MODEL`
(padrão `gpt-4o-mini`). `observacao.js` busca a foto em `VERCEL_PROJECT_PRODUCTION_URL` (padrão `olho-na-pista.vercel.app`).

Não há teste automático. Localmente, o `servir.py` faz o papel de `config.js` e tem um `/api/chat` próprio (Claude);
`/api/observacao` não existe em nenhum servidor local, e o `dev_local.py` responde 404 às três.
