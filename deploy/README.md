# Deploy

Uma imagem Docker só: o front (Vite) é compilado no primeiro estágio e o backend (FastAPI)
serve a SPA em `/`, a API em `/api` e o health em `/health`, tudo na mesma origem.
Sem CORS, sem dois deploys, e o SSE funciona porque é uma conexão HTTP normal.

| Arquivo | Para quê |
|---|---|
| `Dockerfile` | multi-stage: `node:22-slim` + pnpm gera `front/dist`; `python:3.12-slim` + uv instala o backend |
| `Dockerfile.dockerignore` | lido automaticamente pelo BuildKit junto deste Dockerfile |
| `.dockerignore` | mesma lista; copie para a raiz do contexto (a pasta com `backend/` e `front/`) se o builder não ler o arquivo acima |
| `railway.json` | builder Dockerfile, healthcheck em `/health`, 1 réplica, restart em falha |
| `compose.yaml` | roda a mesma imagem local; perfil `db` sobe Postgres com pgvector |
| `initdb/01-vector.sql` | cria a extensão `vector` no Postgres local |

Todos os comandos abaixo rodam **na pasta que contém `backend/` e `front/`**: no seu produto, a raiz
do repositório (é o contexto de build); dentro desta base, `templates/`. Os padrões `**/` do
`.dockerignore` valem igual nos dois lugares.

## Layout dentro da imagem

```
/app/backend      ← WORKDIR; roda `uvicorn app.main:app` (o mesmo alvo do uso local)
/app/.venv        ← dependências (uv sync --no-dev)
/app/front/dist   ← build do front; o backend procura ../front/dist
```

O `CMD` usa a porta de `$PORT` (o Railway injeta) e cai para 8000.

## Testar a imagem local antes de subir

```bash
docker build -f deploy/Dockerfile -t hackathon-app .
docker run --rm -p 8000:8000 --env-file .env hackathon-app
# outro terminal
curl -s localhost:8000/health
```

O `--env-file .env` é o `.env` da pasta onde você está (raiz do produto; `templates/.env` dentro
desta base), o mesmo que o backend lê como `../.env`.

Ou com compose (lê o `../.env` relativo a `deploy/`: o `.env` da raiz do produto, ou
`templates/.env` dentro desta base):

```bash
docker compose -f deploy/compose.yaml up --build
docker compose -f deploy/compose.yaml --profile db up --build   # com Postgres local
```

Com o perfil `db`, coloque no `.env`: `DATABASE_URL=postgresql://app:app@db:5432/app`
(o host `db` só existe dentro do compose; do seu terminal, use `localhost:5432`).

Sem chave da OpenAI, suba com `LLM_FAKE=1` para mostrar a UI sem custo.

## Railway (caminho principal)

Pré-requisito: `npm i -g @railway/cli` e `railway login`.

```bash
# 1. railway.json precisa estar na raiz do que vai ser enviado
cp deploy/railway.json railway.json

# 2. projeto e serviço
railway init                 # cria o projeto e linka esta pasta
railway add --service app    # cria o serviço vazio
railway service app          # deixa o serviço linkado

# 3. variáveis (escolha um jeito)
```

**Jeito A, painel (mais simples):** abra o serviço → **Variables** → **Raw Editor**, cole o
conteúdo do `.env` e salve. Tire `BACKEND_URL` e as variáveis que não vai usar.

**Jeito B, CLI, sem imprimir valores:**

```bash
grep -E '^[A-Z_][A-Z0-9_]*=.+' .env | grep -v '^BACKEND_URL=' | while IFS= read -r line; do
  railway variables --set "$line" --skip-deploys > /dev/null
done
```

Depois:

```bash
# 4. deploy (envia a pasta, respeitando o .gitignore)
railway up --detach

# 5. domínio público
railway domain               # gera https://<algo>.up.railway.app

# 6. conferir
curl -s https://<algo>.up.railway.app/health
railway logs
```

Para a chave do mapa no front (`VITE_MAPTILER_API_KEY`): ela entra no bundle no momento do build.
O Railway repassa as variáveis do serviço como build args, então basta criá-la nas Variables antes do `railway up`.
Ela é pública por natureza; restrinja o domínio dela no painel da MapTiler.

Dicas:

- O healthcheck do deploy espera `/health` responder 200 em até 120 s. Se o boot for lento
  (ingestão de documentos), faça a ingestão fora do boot ou aumente `healthcheckTimeout`.
- `numReplicas: 1` de propósito: o store em memória e o checkpointer não são compartilhados entre réplicas.
- SSE no Railway funciona sem configuração extra. O backend manda `: ping` a cada 15 s, o que
  mantém a conexão viva atrás do proxy.
- O bot do Telegram é um segundo serviço no mesmo projeto: veja `canais/telegram/README.md`.

## Banco: Supabase pelo pooler

O host direto `db.<ref>.supabase.co` só tem IPv6, e muitos provedores (Railway incluso, em boa parte
dos casos) não saem por IPv6. Use o **pooler** do Supabase, que tem IPv4:

```
postgresql://postgres.<ref>:<senha>@aws-0-sa-east-1.pooler.supabase.com:5432/postgres
```

- `<ref>` é o subdomínio do `SUPABASE_URL` (`https://<ref>.supabase.co`).
- `<senha>` é a senha do banco (Project Settings → Database), não a anon key. Se tiver caracteres
  especiais, codifique em URL (`@` vira `%40`, por exemplo).
- **Confirme o host** no painel: botão **Connect** no topo do projeto → aba de connection string.
  A região (`sa-east-1`) e o prefixo (`aws-0`/`aws-1`) mudam por projeto.
- Porta **5432 = session pooler** (recomendado aqui: aceita prepared statements, bom para um app
  com poucas conexões). Porta **6543 = transaction pooler**: se usar, desligue prepared statements
  no driver (`prepare_threshold=None` no psycopg 3).
- Habilite o pgvector uma vez: Database → Extensions → `vector`, ou `create extension if not exists vector;`.
- `python scripts/check-env.py` confere se a conexão abre e se a extensão existe.

## Vercel (alternativa só para o front)

Use quando o backend já está no Railway e você quer o front num domínio da Vercel
(ou um preview por branch):

```bash
cd front
vercel                      # primeiro deploy, cria o projeto
vercel --prod
```

Crie `front/vercel.json` para mandar `/api` ao backend e manter a SPA:

```json
{
  "rewrites": [
    { "source": "/api/:path*", "destination": "https://SEU-APP.up.railway.app/api/:path*" },
    { "source": "/(.*)", "destination": "/index.html" }
  ]
}
```

Cuidado: o proxy da Vercel pode segurar ou cortar streams longos. Teste o chat de ponta a ponta;
se as respostas chegarem de uma vez só ou caírem, aponte o front direto para a URL do Railway
e libere CORS para o domínio da Vercel no backend. Na dúvida, fique com o deploy único no Railway.

## Problemas comuns

| Sintoma | O que olhar |
|---|---|
| Build falha em `pnpm install --frozen-lockfile` | lock desatualizado: rode `pnpm install` no `front/` e faça commit do lock |
| Build falha em `uv sync --frozen` | `uv lock` no `backend/` e commit do `uv.lock` |
| Healthcheck falha no Railway | app escutando em porta fixa: o `CMD` precisa usar `$PORT` |
| Página em branco, `/api` funciona | o `dist` não chegou em `/app/front/dist`; confira o estágio `front` no log do build |
| Chat trava sem resposta | middleware que bufferiza o stream, ou proxy na frente; teste com `curl -N` direto no Railway |
| `could not translate host name db.<ref>.supabase.co` | host direto (IPv6): troque pelo pooler |
