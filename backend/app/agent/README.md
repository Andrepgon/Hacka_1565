# backend/app/agent/

> **Herdado do template `hackathon-base`: nenhuma tela do produto usa esta pasta.**

Chat em LangGraph exposto em `/api/chat`. Os agentes do produto estão em `pre_dado/`, `pos_dado/` e `rotas/`.

| Arquivo | O que faz |
|---|---|
| `graph.py` | Grafo do turno de chat. |
| `router.py` | Decide o próximo passo do chat. |
| `loop.py` | Laço de ferramentas. |
| `turn.py` | Executa um turno e emite eventos. |
| `actions.py`, `commit.py` | Botões de confirmação e gravação do pedido confirmado. |
| `state.py` | Estado do grafo. |
| `prompts/` | Prompts do chat em Markdown. |
