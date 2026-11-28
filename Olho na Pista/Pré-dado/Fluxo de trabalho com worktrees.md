---
tags: [olho-na-pista, pre-dado, processo]
base: hackathon-base/processo/trabalho-em-paralelo.md
---

# Fluxo de trabalho com worktrees

Voltar para [[00 - Nascimento do dado]].

Segue o processo da base do hackathon (`hackathon-base/processo/trabalho-em-paralelo.md`). Regra que não se quebra: **um ticket = uma sessão = um worktree = uma branch**. A `main` está sempre verde.

## Onde fica o código (decidido: mesmo repositório)

O código mora **neste repositório** (Hacka_1565), ao lado do cofre. Ele nasce dos templates da base, como manda `hackathon-base/receitas/novo-projeto-a-partir-dos-templates.md` (skill `iniciar-projeto`):

```
Hacka_1565/
  Olho na Pista/          ← cofre (estas notas)
  dados_SINTETICOS/       ← dados do time
  mapa/
  backend/                ← templates: FastAPI + LangGraph
    app/pre_dado/         ← código do pré-dado (sim, sinal, visao, agente, db)
    data/                 ← recortes: GTFS, ruas, gabarito, imagens
  front/                  ← templates: React + Vite (telas da V0)
  deploy/                 ← Docker + Railway
  docs/CONTRATO.md        ← contrato da base (cópia)
  AGENTS.md, CLAUDE.md
```

Abrir o Claude Code no repositório com a base junto, para as skills acharem as receitas:

```powershell
cd C:\Users\andre\Hacka_1565
claude --add-dir C:\Users\andre\hackathon-base
```

## Tickets do pré-dado

Cada ticket é um arquivo em `.scratch/mvp/issues/NN-slug.md` (formato em `hackathon-base/processo/ticket.md`), com os **arquivos permitidos**.

| Nº | Ticket | Onda | Arquivos permitidos |
|---|---|---|---|
| 01 | Contratos e stubs: SQL das 3 tabelas, modelos pydantic (Captura, Evento de sinal, Ocorrência), funções com stub que devolvem fixture | 0 (um dono, antes dos outros) | `backend/app/pre_dado/db/`, `backend/app/pre_dado/models.py` |
| 02 | Simulador: gabarito, trajeto real, série do acelerômetro, escolha dos quadros | 1 | `backend/app/pre_dado/sim/`, `backend/data/sim/` |
| 03 | Detector de sinal: normal do trecho e os 5 tipos de evento | 1 | `backend/app/pre_dado/sinal/` |
| 04 | Visão: CLIP + RF-DETR sobre os quadros | 1 | `backend/app/pre_dado/visao/` |
| 05 | Agente de percepção: agrupa, pede quadros, score, motivo, grava no Postgres | 2 | `backend/app/pre_dado/agente/` |
| 06 | Tela "Uma viagem" (esquema, gráfico XY, câmera, log) | 1 (contra fixture) | `front/src/pages/Viagem*`, componentes novos |
| 07 | Tela "Fim do dia" (tabela, mapa, placar) | 2 | `front/src/pages/FimDoDia*` |

Donos de contrato (da base): dependências Python (`pyproject.toml`) e Node (`package.json`) têm um dono só. Torch, CLIP e RF-DETR entram num PR pequeno desse dono, mesclado primeiro.

## Comandos (PowerShell)

**1. Marcar o ticket na `main` antes de começar** (todo mundo vê quem pegou):

```powershell
git switch main; git pull --ff-only
# no arquivo do ticket: Status: claimed, Dono: <pessoa>
git commit -am "claim 03-detector-de-sinal"; git push
```

**2. Um worktree por ticket, a partir da `main`:**

```powershell
git worktree add ..\wt-03 -b ticket-03-detector-de-sinal main
cd ..\wt-03\backend; uv sync
```

**3. Abrir o Claude Code dentro de `..\wt-03`** com o prompt de ticket da base: só os arquivos permitidos, testes primeiro com `LLM_FAKE=1` e sem rede, sem ler `.env`, sem mudar `pyproject.toml` nem `package.json`.

**4. Commit pequeno a cada passo que funciona** (a pessoa sobe a branch):

```powershell
git add -A; git commit -m "ticket-03: impacto vertical acima do normal do trecho"
git push -u origin HEAD
```

**5. Fila de merge (uma pessoa só, o integrador):**

```powershell
cd C:\Users\andre\Hacka_1565
git switch main; git pull --ff-only
git merge --no-ff origin/ticket-03-detector-de-sinal
cd backend; uv run pytest -q; uv run ruff check .
git push
```

Testes vermelhos na `main`: reverter na hora (`git revert -m 1 <hash>`), sem consertar em cima. Depois de cada merge, quem está em outro ticket faz `git pull --rebase origin main` no seu worktree.

**6. Limpar:**

```powershell
git worktree list
git worktree remove ..\wt-03; git branch -d ticket-03-detector-de-sinal
```

## Regras

- O ticket 01 (contratos e stubs) entra **antes** de abrir as outras sessões. Senão cada uma inventa o seu formato.
- Sessão de agente não faz deploy nem chamada paga, e não lê `.env`.
- O júri lê o histórico: commits pequenos e com mensagem clara.
- Tudo que for simulado leva `simulado = true` e o selo na tela.
- Antes de cada merge, rodar a skill `review-de-agente` da base.
