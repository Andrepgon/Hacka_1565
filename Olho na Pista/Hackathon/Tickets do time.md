---
tags: [olho-na-pista, hackathon, tickets]
---

# Tickets do time

Voltar para [[00 - Início]].

Uma sessão (e um `git worktree`) por ticket. Cada ticket diz **quais arquivos pode tocar**. `CONTRATO.md`, `actions.py`, `events.py`/`events.ts` e `settings.py` têm **um dono só**: os outros pedem a mudança.

| Ticket | Dono | Arquivos | Pronto quando |
|---|---|---|---|
| **T0 — Esqueleto e contrato** | Integrador | raiz, `CONTRATO.md`, `settings.py`, deploy | Repositório novo, app no ar no Railway com `LLM_FAKE=1`, modelo de dados criado |
| **T1 — Dados e simulador** | Pessoa de dados | `backend/app/sim/`, `backend/app/geo/`, `backend/data/` | Recortes salvos (GTFS reduzido, logradouros, DNIT); simulador gera eventos com ruído e gabarito; `bus_impact` testado |
| **T2 — Sentinela** | Backend A | `backend/app/sentinela/`, ferramentas da Sentinela, `commit.py` (`open_ticket`, `review_evidence`) | Evento vira chamado, anexo, revisão ou descarte com motivo; foto classificada; testes sem rede |
| **T3 — Planejador e Roteirizador** | Backend B | `backend/app/planning/`, `backend/app/routing/`, ferramentas, `commit.py` (`approve_schedule`, `approve_route`) | Agenda em dias úteis com atrasos; rota com km antes e depois; proposta → confirm |
| **T4 — Front** | Front | `front/src/pages/`, `front/src/components/` | Quatro abas, selo SIMULADO, linha do tempo, botões dos portões |
| **T5 — Usuário, README e pitch** | Quem tiver mais contato | `README.md`, `docs/` | Entrevista feita, README com o passo a passo do jurado e a lista do que veio pronto, pitch ensaiado |

## Com 4 pessoas

- Pessoa 1: T0 + T1
- Pessoa 2: T2
- Pessoa 3: T3
- Pessoa 4: T4 + T5 (a entrevista com o usuário é a primeira coisa a fazer)

## Ordem de integração

1. T0 no ar (deploy cedo).
2. T1 entrega os eventos simulados e as funções de geo.
3. T2 abre chamados no banco.
4. T3 lê chamados e propõe agenda e rota.
5. T4 liga as telas aos endpoints.
6. T5 grava o roteiro em cima do que está no ar.

Ver também: [[Escopo do MVP e cortes]], [[Arquitetura técnica]].
