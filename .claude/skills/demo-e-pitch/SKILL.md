---
name: demo-e-pitch
description: Use na reta final do hackathon (ou quando pedirem README para a banca, roteiro de demo, plano B ou pitch). Lê o repositório atual do produto e gera o README da banca, o roteiro da demo com perguntas que funcionam e o pitch de 3 minutos, seguindo playbook/pitch-e-demo.md.
---

# Demo e pitch a partir do repositório atual

Modelos: `playbook/pitch-e-demo.md` (pitch de 3 min, roteiro, plano B, README da banca).
Critérios que pesam: usuário real e específico, caminho plausível de adoção pela cidade
(`playbook/README.md`).

## Levante os fatos (não invente)

1. Leia `AGENTS.md`, a spec (`.scratch/mvp/spec.md` ou onde estiver), `docs/CONTRATO.md`, `git log --oneline`.
2. Liste o que existe de verdade: ações em `backend/app/agent/actions.py`, ferramentas registradas
   (`backend/app/tools/*.py` com `@tool`), canais, dados usados (`backend/datasets/`, `documentos/`,
   APIs chamadas), URL do deploy.
3. Rode `cd backend && uv run pytest -q` e, se o produto já criou, o golden set do produto
   (`uv run python eval/run_eval.py <url> eval/questions.yaml final`; o runner e as 10 perguntas
   não vêm no template, são criados pela parte 2 de `receitas/golden-set-de-avaliacao.md`). Use só
   perguntas que passam no roteiro da demo.
4. Pergunte ao time o que falta: nome e frase do usuário real, números do problema (com fonte),
   nomes do time. Não invente número, citação nem depoimento: deixe `[PREENCHER]`.

## Gere (no repositório do produto)

1. `README.md` da banca, na estrutura de `playbook/pitch-e-demo.md` ("README para a banca"):
   problema, usuário, como funciona (diagrama mermaid do fluxo real: UI → `/api/chat` → roteador →
   ações → ferramentas), como o agente decide (lista fechada, confirmação antes de escrever,
   citações conferidas), dados usados, como rodar (`LLM_FAKE=1` incluso), o que funciona hoje vs.
   próximo passo, caminho de adoção, time.
2. `docs/roteiro-demo.md`: 5 a 7 passos (como em `playbook/estrategia-6h30.md`), cada um com a frase exata a digitar, o que deve aparecer
   na tela (passos, mapa, fontes, proposta) e o tempo. Inclua o plano B: vídeo gravado,
   `LLM_FAKE=1`, dados semeados. Com `LLM_FAKE=1` o servidor usa a heurística de demonstração
   (`app/fake_llm.py`): responde de forma plausível, mas não segue um roteiro e não chama
   ferramentas novas. O `FakeScript` roteirizado só funciona dentro do processo, nos testes; não
   prometa uma demo roteirizada por variável de ambiente. Rode as frases do plano B com
   `LLM_FAKE=1` antes e anote o que aparece de verdade.
3. `docs/pitch.md`: roteiro de 3 minutos por blocos de tempo (problema e usuário, demo, como
   funciona, adoção, pedido), em fala natural.

## Regras

- Tudo que for afirmado no README precisa existir no código ou no deploy. Separe "funciona hoje"
  de "próximo passo" sem exagero.
- Não publique nada nem faça push sem o ok do usuário. Mostre os três arquivos e pergunte.
