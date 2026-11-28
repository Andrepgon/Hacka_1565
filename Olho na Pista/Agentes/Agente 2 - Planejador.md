---
tags: [olho-na-pista, agente]
agente: planejador
---

# Agente 2 — Planejador (agenda com prazos)

Voltar para [[00 - Início]].

> [!abstract] Missão
> Dizer **quais chamados cada equipe faz em cada dia**, sem estourar o prazo de 6 dias úteis. Quando não cabe, mostrar o que vai atrasar e as opções. O gestor aprova.

## Entradas

- Chamados `aberto` e `reaberto` da Seconserva, vindos da [[Agente 1 - Sentinela|Sentinela]].
- Equipes: base, turno, capacidade (buracos por dia e toneladas de massa por dia).
- Calendário de dias úteis do Rio (com feriados).
- Impacto no transporte: linhas e viagens por dia que passam no trecho (GTFS: `shapes`, `trips`, `frequencies`).
- Restrições do gestor, em linguagem natural ("equipe 2 de folga na sexta").

## Pontuação (em código, pesos visíveis na tela)

| Fator | Como mede | Peso inicial |
|---|---|---|
| Gravidade | 1 a 5, da Sentinela | 3 |
| Risco de acidente | sim/não (foto ou relato) | 3 |
| Impacto no ônibus | viagens de ônibus por dia no trecho, normalizado | 2 |
| Hierarquia da via | campo `hierarquia` do logradouro (ex.: arterial pesa mais que local) | 1 |
| Relatos | número de evidências somadas | 1 |
| Folga até o prazo | dias úteis restantes | entra como regra de ordem, não como peso |

Seattle dá prioridade a reparo em rota de ônibus, "o resto sendo igual". Aqui o peso do ônibus é explícito e ajustável ([[Casos de referência]]).

## Montagem da agenda (em código)

1. Calcula o prazo de cada chamado em dias úteis.
2. Para cada dia da semana, e para cada equipe:
   - primeiro os chamados que **vencem** até aquele dia (prazo mais cedo primeiro);
   - depois os de maior pontuação;
   - respeitando a capacidade da equipe e a região da base.
3. O que não coube vira **alerta de atraso**, com a data prevista.

Um algoritmo simples e explicável ganha de um ótimo caixa-preta: o gestor precisa entender por que a Rua X ficou para quinta.

## O que o LLM faz

- **Traduz pedido em restrição validada.** "Equipe 2 de folga na sexta" vira `{"type": "team_unavailable", "team": "E2", "date": "2026-12-04"}`. O código valida (a equipe existe? a data é dia útil?) antes de recalcular.
- **Explica** a agenda e cada atraso, citando a pontuação.
- **Propõe opções** quando não cabe (até 4, pelo contrato): hora extra no sábado, mutirão, emprestar a equipe vizinha, ou aceitar o atraso nos itens de menor impacto.
- **Responde perguntas** como "por que a Rua X ficou para quinta?" e "o que acontece se eu antecipar a Av. Y?".

## Humano no fluxo

A agenda é uma **proposta**. O gestor vê o resumo e confirma ou cancela. Só depois do `confirm` a agenda é gravada (`approve_schedule` em `commit.py`). Cada versão fica registrada com as restrições usadas. Ver [[Decisões humanas e auditoria]].

## Exemplo de conversa

> **Gestor:** Planeja a semana da AP3.
> **Planejador:** 42 chamados abertos, 3 equipes. Cabem 38 no prazo. Quatro atrasam 1 dia: duas ruas locais em Irajá e duas em Vista Alegre, todas sem linha de ônibus. Quer ver as opções?
> **Gestor:** E se a equipe 3 fizer sábado?
> **Planejador:** Com o sábado, os 42 cabem no prazo. Proposta pronta para aprovar.

## Equidade

A tela mostra, por bairro, quantos chamados vieram do cidadão e quantos do ônibus. Bairro com muito buraco achado pelo ônibus e pouca reclamação é sinal de demanda escondida. É o problema que San Diego encontrou na auditoria.

## Como medir

Um cenário fixo (ex.: 40 chamados, 2 equipes) comparando o Planejador com a ordem de chegada (FIFO): chamados entregues no prazo e "viagens de ônibus por dia × dias com buraco" evitadas.

Ver também: [[Agente 3 - Roteirizador]].
