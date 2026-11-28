---
tags: [olho-na-pista, arquitetura, humano-no-fluxo]
---

# Decisões humanas e auditoria

Voltar para [[00 - Início]].

A rubrica dá 20 pontos para "os agentes fazem o trabalho de verdade, com ferramentas, decisão e revisão humana". A nota 5 pede que **cada decisão seja rastreável** e que os agentes **saibam quando chamar o humano**. Esta nota define os três portões.

## Os três portões

| Portão | Agente | Quando chama o humano | Quem decide | Botões |
|---|---|---|---|---|
| 1. Evidência | [[Agente 1 - Sentinela\|Sentinela]] | Confiança média, ou foto que parece obra de concessionária | Operador de triagem | Confirmar, Descartar |
| 2. Agenda | [[Agente 2 - Planejador\|Planejador]] | Sempre: a agenda da semana é proposta | Gestor de conservação | Aprovar, Ajustar |
| 3. Rota | [[Agente 3 - Roteirizador\|Roteirizador]] | Rota do dia e todo replanejamento por urgência | Gestor aprova, encarregado executa | Aprovar; Reparado (foto), Não executado (motivo) |

## O que fica gravado

Cada portão grava um registro `Decision` ([[Modelo de dados]]):
- o que o agente propôs (resumo), com qual modelo e qual versão de prompt;
- a evidência usada (ids de eventos, pontuação, regras disparadas);
- a decisão humana, quem, quando e o motivo;
- para a Sentinela em confiança alta, `outcome = auto` com a regra que permitiu.

Na tela, cada chamado tem uma **linha do tempo** com todos esses registros. É o que o jurado abre para conferir.

## O humano ensina o agente

- Descarte com motivo "quebra-molas" coloca o ponto na lista `known_false_positives`. O próximo pico ali é filtrado.
- Baixa "Não executado: obra de concessionária" faz a Sentinela encaminhar o chamado para a fiscalização.
- Ajustes recorrentes do gestor (ex.: sempre antecipa via com escola) viram sugestão de peso na pontuação, que o gestor aceita ou não.

## Métrica de concordância

Proporção de casos em que o humano concordou com o agente, por portão. A trilha Prefeitura usa uma meta de 85% de concordância entre IA e operador. Serve de referência para mostrar no pitch.

## Regra de gravação

- Nada que afete a agenda ou a rota é gravado sem `confirm` (`commit.py`, `COMMIT_HANDLERS`).
- A exceção é a Sentinela em confiança alta, que abre chamado no banco do produto. A regra que permite isso está em código e é testada.
- Botão só envia `confirm` ou `cancel` (contrato `BUTTON_ACTIONS`). O ajuste do gestor entra como mensagem no chat e gera uma proposta nova.
