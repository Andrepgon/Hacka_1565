"""Chat do template: um turno de conversa com roteador, grafo e laço de ferramentas.

Este pacote veio da base do hackathon (hackathon-base) e atende só a rota `POST /api/chat`
(`app/api/chat.py`). Nenhuma tela do Olho na Pista usa esse chat: o time decidiu que o produto
não é um chat, e sim uma aplicação de gestão com telas próprias (`Olho na Pista/Hackathon/Decisões
de produto (telas e agentes).md`, item 1). O front React do template, que chamava esta rota, não é
usado na demo (README.md).

O cofre previa hospedar neste grafo o Planejador e o Roteirizador (`Olho na Pista/Arquitetura/
Arquitetura técnica.md`); os dois não foram implementados. Os agentes do produto têm laços
próprios em `app/pre_dado/` e `app/pos_dado/` e não importam este pacote.

Peças:
    - `graph.py`: grafo LangGraph do turno (trava de escopo, roteador e um nó por ação).
    - `router.py` e `actions.py`: decisão estruturada do LLM (modelo de linguagem) e a lista
      fechada de ações.
    - `loop.py`: laço em que o modelo chama ferramentas e cita fontes numeradas.
    - `turn.py`: o turno inteiro como gerador de eventos SSE (Server-Sent Events, eventos
      enviados pelo servidor numa resposta HTTP aberta).
    - `commit.py`: o que a ação `confirm` executa.
"""
