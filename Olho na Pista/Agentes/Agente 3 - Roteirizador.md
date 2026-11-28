---
tags: [olho-na-pista, agente]
agente: roteirizador
---

# Agente 3 — Roteirizador (rota das equipes)

Voltar para [[00 - Início]].

> [!abstract] Missão
> Para cada equipe e cada dia da agenda aprovada, montar **a ordem das visitas**: menos quilômetros, dentro do horário de trabalho e longe dos corredores de ônibus na hora do pico. Replanejar quando chega um chamado urgente.

## Entradas

- Agenda aprovada do dia ([[Agente 2 - Planejador]]).
- Base da equipe, horário de trabalho (ex.: 8h às 17h) e capacidade do caminhão em massa asfáltica.
- Tempo de serviço por gravidade (hipótese: 20, 30 ou 45 minutos, a calibrar na entrevista).
- Movimento de ônibus por hora em cada trecho (GTFS `frequencies`): define a janela de cada parada.

## Otimização (em código)

- Problema de roteirização com janelas de tempo, resolvido com **OR-Tools**.
- Matriz de distâncias:
  - **Plano A:** OSRM (servidor de demonstração). Serve para poucas chamadas na demo, não para produção: a política do projeto proíbe uso pesado e o servidor pode sair do ar.
  - **Plano B:** distância em linha reta × fator de desvio urbano (hipótese 1,4, a calibrar). Funciona sem rede.
- Janela de cada parada: trecho com muitas viagens de ônibus fica fora do pico da manhã e da tarde, quando possível.
- Plano de contingência se o OR-Tools não ficar pronto: vizinho mais próximo + 2-opt.

## O que o LLM faz

- **Explica a rota**, por exemplo: "comecei por esta avenida porque passam 6 linhas nela e o reparo precisa terminar antes do pico das 16h" (exemplo ilustrativo, números fictícios).
- **Replaneja no meio do dia.** Quando chega um chamado de gravidade 5, decide em qual equipe encaixar (chamando a otimização para cada opção) e propõe ao gestor.
- **Gera a instrução da equipe**: lista de paradas com endereço, gravidade, foto e link de navegação.

## Humano no fluxo

- O gestor aprova a rota (ou a troca, no replanejamento).
- O encarregado marca cada parada como **Reparado** (com foto) ou **Não executado** (com motivo: "é obra de concessionária", "carro estacionado em cima", "precisa de recapeamento").
- O motivo volta para os outros agentes: "obra de concessionária" faz a [[Agente 1 - Sentinela|Sentinela]] encaminhar, e "recapeamento" tira o caso da fila do tapa-buraco.

## Saída na tela

- Mapa com as paradas numeradas e a ordem.
- Totais: quilômetros, horário previsto de cada parada e fim do dia.
- **Comparação:** quilômetros na ordem da agenda contra quilômetros na rota otimizada.

> [!note] Limite do contrato
> O `tool.display` dos templates desenha `points`, mas não linhas. Para mostrar o traçado da rota é preciso uma chave nova (ex.: `lines`), o que muda o contrato. Para o MVP, pontos numerados bastam. Ver [[Arquitetura técnica]].

## Como medir

- Quilômetros economizados em relação à ordem da agenda e ao vizinho mais próximo.
- Percentual de paradas dentro da janela.
- Tempo de replanejamento quando entra um chamado urgente.

Ver também: [[Ferramentas dos agentes]].
