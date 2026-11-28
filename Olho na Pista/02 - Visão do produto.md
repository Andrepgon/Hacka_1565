---
tags: [olho-na-pista, produto]
---

# Visão do produto

Voltar para [[00 - Início]].

## O que é

Uma **central de conservação viária** para a Prefeitura, com três telas e três agentes:

| Tela | Para quem | Agente |
|---|---|---|
| **Mapa de chamados** (entrada e triagem) | Operador de triagem | [[Agente 1 - Sentinela]] |
| **Agenda da semana** | Gestor de conservação | [[Agente 2 - Planejador]] |
| **Rota do dia** | Encarregado de equipe | [[Agente 3 - Roteirizador]] |

Mais uma tela de apoio: o **simulador de frota**, que faz ônibus reais (trajetos GPS da SMTR) passarem por buracos escondidos e gera os sinais. Ver [[O que é real e o que é simulado]].

## Por que o ônibus

- A frota passa pela cidade inteira todo dia. Num sábado de manhã, o GPS da SMTR tinha cerca de 4,1 mil veículos (dados do desafio).
- Ônibus é pesado e sente o buraco no acelerômetro. O Pothole Patrol (MIT, Boston, táxis) mostrou que dá para detectar falhas de pavimento com acelerômetro e GPS ([[Casos de referência]]).
- Vários ônibus passando no mesmo ponto confirmam o buraco sem depender de reclamação.
- A Prefeitura já recebe dados embarcados: o COM Rio, inaugurado em 01/10/2026, junta GPS, bilhetagem e câmeras dos coletivos ([[Contexto do Rio]]).
- O contrato do Sistema RIO exige **câmera frontal Full HD** nos ônibus novos e manda entregar as imagens à Prefeitura por API, em formato próprio para visão computacional. Esses ônibus já rodam em Santa Cruz e Campo Grande ([[Câmeras e sensores dos ônibus]]).

## Como cada agente decide

| Agente | Entrada | O LLM faz | O código decide | O humano |
|---|---|---|---|---|
| Sentinela | Foto do cidadão, pico de vibração, imagem do ônibus | Lê a imagem: é buraco? gravidade? parece obra de concessionária? | Raio de duplicado, agrupamento de vibrações, regra de quem é a via, limiar de confiança | Revisa os casos de confiança média |
| Planejador | Chamados abertos, equipes, calendário | Traduz pedido do gestor em restrição, explica a agenda, propõe opções quando não cabe | Pontuação, prazo em dias úteis, encaixe por capacidade | Aprova ou ajusta a agenda |
| Roteirizador | Agenda aprovada do dia, base da equipe | Explica a rota, decide onde encaixar um chamado urgente | Otimização de rota (OR-Tools) com janelas | Executa e dá baixa com foto |

**Princípio:** o LLM infere, o código decide. A decisão que importa (abrir, agendar, ordenar) sai de regra ou de otimização em código, que dá para auditar e testar. O LLM interpreta, explica e conversa.

## O ciclo fechado

O que diferencia o produto de um formulário é o laço:
**detecta → abre → agenda → roteiriza → conserta → verifica**.

Depois do conserto, os próximos ônibus que passam no ponto confirmam: sem pico de vibração, o chamado fecha; com pico, a Sentinela sugere reabrir. Ver [[03 - Fluxo ponta a ponta]].

## O que o produto não é

- **Não substitui o 1746.** Não há API para abrir chamado lá. O produto é o backoffice da Conservação, e a integração com o sistema de atendimento fica como próximo passo.
- **Não é detecção por câmera fixa.** Isso já está no edital IplanRio 03/2025 ([[Contexto do Rio]]).
- **Não é um chatbot para o cidadão.** O cidadão só manda foto e localização.

Ver também: [[Diferença para o ChatGPT]], [[Escopo do MVP e cortes]].
