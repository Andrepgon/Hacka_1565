---
name: spec-rapida
description: Use logo depois da abertura do hackathon, quando o time trouxer o problema apresentado (texto, foto do slide, anotações, áudio transcrito) ou pedir "faz a spec", "quebra em tickets", "divide o trabalho". Transforma o problema na spec rápida preenchida (processo/spec-rapida.md) e em tickets prontos para sessões em paralelo.
---

# Spec rápida + tickets para trabalho em paralelo

Modelos: `processo/spec-rapida.md` (template e exemplo), `processo/ticket.md`,
`processo/trabalho-em-paralelo.md` (papéis, donos de contrato, ondas). Ideias e dados:
`playbook/rio/ideias-por-trilha.md`, `playbook/rio/fontes-de-dados.md`.

## 1. Entreviste antes de escrever (no máximo 6 perguntas, numa mensagem só)

- Quem é o usuário real, com nome ou papel concreto? Ele está no evento e pode testar?
- Qual é o **único fluxo** da demo, do primeiro "oi" ao resultado?
- Que dado ou sistema existe de verdade (dataset, API, documento)? O que é plano B se faltar?
- O agente só responde, ou também escreve algo fora do chat (precisa de `propose` → `confirm`)?
- Canal: web, Telegram, WhatsApp?
- O que está explicitamente fora do escopo hoje?

Se o time não souber, proponha uma resposta e marque como hipótese.

## 2. Escreva a spec

Copie o template de `processo/spec-rapida.md` para `.scratch/mvp/spec.md` no repositório do produto
(ou mostre no chat se o repositório ainda não existe) e preencha todas as seções:

- histórias com linha `Aceite:` testável, incluindo caminhos negativos (não achou, fora do escopo,
  usuário cancela);
- **ações do agente**: lista fechada que bate com `backend/app/agent/actions.py`
  (`answer`, `agent`, `clarify`, `propose`, `confirm`, `cancel`, mais as novas que o fluxo exigir;
  o nome da ação de pesquisa com ferramentas é `agent`);
- tabela de ferramentas e dados com o plano B de cada uma;
- riscos e perguntas abertas; ordem dos tickets;
- os dois golden sets, sem misturar: uns 20 casos frase → ação para o roteador
  (`backend/tests/golden/router_cases.yaml`) e as 10 perguntas do produto escritas com o usuário
  real (`backend/eval/questions.yaml`); os dois são criados pela receita
  `receitas/golden-set-de-avaliacao.md`.

## 3. Quebre em tickets

Um arquivo por ticket em `.scratch/mvp/issues/NN-<slug>.md` no formato de `processo/ticket.md`
(Status, Depende de, Arquivos permitidos, Não toca, critérios de aceite, testes, fora do escopo).

- Antes da onda 0 (10:30–11:00, fora dos tickets): deploy do esqueleto com `LLM_FAKE=1`, URL pública com
  `/health` até as 11:00 (`receitas/deploy-railway.md`), feito por B com o ok de A. Sem URL às 11:00, o time
  inteiro para e resolve (`playbook/estrategia-6h30.md`).
- Onda 0 (ticket 01, 11:00–11:30, B numa sessão só): descrições das ações em `actions.py`, assinaturas das
  ferramentas com stub que devolve fixture, eventos novos em `events.py`/`events.ts` (se houver), prompt v1 e
  esqueleto do golden set do roteador. Não entram aqui `docs/CONTRATO.md` (ninguém muda no dia) nem
  `settings.py`/`.env.example` (dono A), como está em `processo/trabalho-em-paralelo.md`.
- Ondas 1 e 2: tickets que não tocam os mesmos arquivos, um por pessoa/sessão, nos papéis de
  `processo/trabalho-em-paralelo.md` (A produto/integração, B agente/backend, C front, D dados/ferramentas/canais).
- Cada ticket aponta a receita que resolve (`receitas/*.md`).

## 4. Mostre e confirme

Mostre a spec e a tabela de tickets (número, título, dono sugerido, depende de, arquivos).
Peça o ok do time antes de criar worktrees ou começar código.
