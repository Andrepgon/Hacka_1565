---
tags: [olho-na-pista, hackathon]
---

# Rubrica: como pontuamos

Voltar para [[00 - Início]].

Nota final = Impacto × 6 + Fluxo agêntico × 4 + Produto × 3 + Engenharia × 3 + Ideia × 2 + Apresentação × 2 (cada critério de 1 a 5). Empate: vence a maior nota em Impacto.

| Critério | Peso | O que o jurado procura | Como respondemos | Prova na demo |
|---|---|---|---|---|
| Impacto real | 30 | O usuário usaria hoje? | Gestor da Seconserva com prazo de 6 dias úteis e fila guiada por reclamação. Falta o **usuário com nome** ([[01 - Problema e usuário]]) | Números da entrevista; chamados no prazo antes e depois |
| Fluxo agêntico | 20 | Ferramentas, decisão própria, revisão humana, rastreabilidade | 3 agentes com ferramentas reais, 3 portões humanos, linha do tempo de cada chamado ([[Decisões humanas e auditoria]]) | Jurado abre um chamado e vê quem decidiu o quê |
| Produto | 15 | Concluir a tarefa na 1ª tentativa e entender o resultado | Três telas, uma por papel; o README diz o que clicar | Jurado roda o simulador, manda uma foto e aprova uma agenda |
| Engenharia | 15 | Robusto, auditável, lida com dado ruidoso | Código decide (regras, otimização), LLM interpreta; simulador com gabarito e ruído; testes sem rede | Métricas da Sentinela contra o gabarito; testes passando |
| Ideia | 10 | Ângulo novo | A frota de ônibus como sensor da cidade e o ciclo fechado (detecta → agenda → rota → verifica) | Verificação pós-conserto pelos próprios ônibus |
| Apresentação | 10 | Pitch, demo ao vivo, honestidade | Dizer o que é simulado e o que viria depois | Roteiro em [[Roteiro da demo]] |

## O que tira ponto (evitar)

- Chat que só responde perguntas em cima de um prompt (Fluxo agêntico 1).
- Sequência fixa de prompts (Fluxo agêntico 2).
- Simulação sem selo ou sem aviso no README (risco de desclassificação).
- Deploy que só roda em `localhost` (desclassifica).
- Rota ou agenda que não muda quando os dados mudam (parece resultado fixo).
