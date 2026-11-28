---
tags: [olho-na-pista, moc]
status: ideia em definição
data: 2026-11-28
evento: Builders Day Rio (1565 + Taicor)
---

# Olho na Pista

> [!abstract] Em uma frase
> O ônibus sente o buraco, um agente abre o chamado, outro decide em que dia a Prefeitura conserta (respeitando o prazo) e um terceiro monta a rota da equipe. A Prefeitura aprova cada passo.

Nome provisório. Usuário principal: **a Prefeitura do Rio** (Secretaria Municipal de Conservação, a Seconserva). O cidadão e a frota de ônibus são as fontes dos chamados.

## Os três agentes

| Agente | Pergunta que responde | Quem aprova |
|---|---|---|
| [[Agente 1 - Sentinela]] | Tem buraco aqui? É chamado novo ou repetido? De quem é a via? | Operador revisa os casos duvidosos |
| [[Agente 2 - Planejador]] | Quais chamados a gente faz em cada dia, sem estourar o prazo? | Gestor da Conservação aprova a agenda |
| [[Agente 3 - Roteirizador]] | Em que ordem a equipe visita os buracos do dia? | Encarregado da equipe executa e dá baixa |

## Mapa do cofre

**Glossário:** [[CONTEXT]]

**Pré-dado (frente em construção)**
- [[00 - Nascimento do dado]] (esquemática)
- [[Estado do código do pré-dado]]
- [[Tabelas de evidência (capturas e eventos_sinal)]]
- [[Onde instalar o acelerômetro (OF 1721-59)]]
- [[V0 da apresentação do pré-dado]]
- [[Decisões em aberto do pré-dado]]
- [[Fluxo de trabalho com worktrees]]

**Pós-dado**
- [[Estado do código do pós-dado]]

**Produto**
- [[01 - Problema e usuário]]
- [[02 - Visão do produto]]
- [[03 - Fluxo ponta a ponta]]

**Agentes**
- [[Agente 1 - Sentinela]]
- [[Agente 2 - Planejador]]
- [[Agente 3 - Roteirizador]]

**Arquitetura**
- [[Arquitetura técnica]]
- [[Modelo de dados]]
- [[Tabela ocorrencias (contrato pré → pós)]]
- [[Ferramentas dos agentes]]
- [[Decisões humanas e auditoria]]

**Dados**
- [[Fontes de dados]]
- [[O que é real e o que é simulado]]
- [[Câmeras e sensores dos ônibus]]

**Hackathon**
- [[Rubrica]]
- [[Escopo do MVP e cortes]]
- [[Roteiro da demo]]
- [[Tickets do time]]
- [[Riscos e perguntas abertas]]
- [[Pontos de observação (Gabriel)]]
- [[Hardware, custo e impacto (estimativa)]]

**Pesquisa**
- [[Casos de referência]]
- [[Contexto do Rio]]
- [[Serviços e órgãos do 1746]]
- [[Órgãos por tema (vias, semáforos, quebra-molas, ônibus, rodovias)]]
- [[Diferença para o ChatGPT]]
- [[Decisão - 1746 ou Conservação direto]]
- [[Ideia descartada - Comlurb]]
- [[Sistemas da Prefeitura (stack)]]
- [[Seconserva - Relatório de Gestão 2024]]

## Notas anteriores do time
- [[Análise do problema (notas)]]
- [[Ideia de acionar órgão com agente]]

> [!warning] Antes de codar
> Leia [[O que é real e o que é simulado]]. Pela regra do evento, resultado fixo apresentado como se fosse ao vivo desclassifica. Tudo o que for simulado aparece com o selo **SIMULADO** na tela.
