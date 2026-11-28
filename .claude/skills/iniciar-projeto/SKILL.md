---
name: iniciar-projeto
description: Use no começo do hackathon, ou quando pedirem para criar o produto, "começar o projeto", "montar o repositório" ou "subir a base". Cria o repositório novo do produto numa pasta separada a partir de templates/ (backend, front, deploy, canais), renomeia, prepara o .env, roda com LLM_FAKE=1, faz o primeiro commit e prepara o primeiro deploy.
---

# Iniciar projeto a partir dos templates

Receita completa: `receitas/novo-projeto-a-partir-dos-templates.md`. Contrato: `templates/CONTRATO.md`.

## Antes de começar, pergunte (uma vez, tudo junto)

1. Nome curto do produto (vira pasta, repositório e título) e onde criar a pasta (padrão: ao lado deste repositório).
2. Uma frase de escopo para `APP_SCOPE`.
3. Canais: só web, Telegram, WhatsApp?
4. Pode criar o repositório no GitHub (`gh repo create --private`) e fazer push? Pode criar o projeto no Railway?

Se já existir a spec rápida preenchida (`.scratch/mvp/spec.md` no produto, feita pela skill
`spec-rapida` com o modelo de `processo/spec-rapida.md`) ou ela estiver na conversa, use dela.

## Passos

1. Crie a pasta e copie com `tar`, excluindo `.venv`, `node_modules`, `dist`, `.pytest_cache`,
   `__pycache__`, `rag_index` e `data` (comando exato na receita, passo 1). Copie também
   `.env.example`, `.gitignore`, `scripts/check-env.py`, `templates/CONTRATO.md` → `docs/CONTRATO.md`
   e `.claude/settings.json` e `.claude/skills/`. Sem canal, não copie `canais/`.
   Avise o usuário para abrir o Claude Code no produto com `claude --add-dir <caminho desta base>`.
2. Coloque o `.env` na raiz do produto: o backend já lê `../.env` (a raiz) e depois `backend/.env`
   (o segundo ganha); nada a mudar em `settings.py`. Os `RAG_*` seguem a mesma regra.
3. Renomeie (tabela do passo 3 da receita): `backend/pyproject.toml`, título do `FastAPI` em
   `backend/app/main.py`, `front/package.json`, `VITE_APP_NAME` em `front/.env.local`,
   exemplos em `front/src/config.ts`, `name`/`image` em `deploy/compose.yaml`.
4. `.env`: peça ao usuário para copiar o arquivo de chaves dele para `.env` na raiz do produto
   (ou rode o `cp` se ele autorizar). **Nunca leia nem imprima o `.env`.** Defina `APP_SCOPE`
   pedindo ao usuário ou com `sed` numa linha vazia. Rode `python scripts/check-env.py --offline`.
5. Rode e prove:
   - `cd backend && uv sync && uv run pytest -q` (e `uv run ruff check .`)
   - `cd front && pnpm install && pnpm test --run`
   - `LLM_FAKE=1 uv run uvicorn app.main:app --port 8000` em segundo plano e
     `curl -s localhost:8000/health` (deve vir `"status": "ok"`). Pare o servidor depois.
6. Escreva `AGENTS.md` do produto (o que é, usuário, ações, como rodar e testar, o que nunca
   fazer sem o humano; modelo em `conhecimento/processo-com-agentes-de-codigo.md`, seção 1) e
   `CLAUDE.md` com uma linha: `@AGENTS.md`.
7. `git add -A`, confira `git status` (nenhum `.env`, `node_modules`, `.venv`), primeiro commit.
   Com autorização: `gh repo create <nome> --private --source . --push`.
8. Deploy cedo: siga `receitas/deploy-railway.md` (com `LLM_FAKE=1` nas Variables se ainda não
   houver chave). A meta do dia é o esqueleto no ar até as 11:00 (`playbook/estrategia-6h30.md`).
   Os passos de login (`railway login`) são do usuário.

## Ao terminar, mostre

- Caminho da pasta nova, URL do repositório e (se houve deploy) a URL pública e o `/health`.
- Saída resumida dos testes.
- O que ficou pendente (chave faltando, deploy não feito, canal não configurado).
