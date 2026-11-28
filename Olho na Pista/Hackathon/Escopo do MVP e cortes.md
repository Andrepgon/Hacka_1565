---
tags: [olho-na-pista, hackathon, escopo]
---

# Escopo do MVP e cortes

Voltar para [[00 - Início]].

Três agentes num dia é muito. A regra é ter **um fluxo de ponta a ponta funcionando** antes de enfeitar qualquer parte.

## P0: o mínimo que demonstra os três agentes

- [ ] Banco de chamados + mapa com os chamados e seus estados.
- [ ] Simulador de frota com 2 ou 3 linhas reais, buracos escondidos e ruído, com selo SIMULADO.
- [ ] **Sentinela:** agrupamento de vibração, duplicado por raio, geocoding de logradouro, regra de responsável (municipal / Linha Amarela / federal / concessionária), fila de revisão com Confirmar e Descartar.
- [ ] **Sentinela:** foto do cidadão classificada pelo LLM com visão.
- [ ] **Planejador:** pontuação + agenda por equipe e por dia em dias úteis, com atrasos marcados, proposta → `confirm`.
- [ ] **Roteirizador:** ordem das paradas por equipe (vizinho mais próximo + 2-opt) e km antes e depois.
- [ ] Linha do tempo do chamado (registros `Decision`).
- [ ] Deploy no Railway e README com o passo a passo do jurado.

## P1: deixa forte

- [ ] OR-Tools com janelas de tempo (evitar corredor de ônibus no pico).
- [ ] Impacto no ônibus pelo GTFS na pontuação.
- [ ] Restrição do gestor em linguagem natural ("equipe 2 de folga sexta") virando restrição validada.
- [ ] Baixa da equipe com foto e motivo.
- [ ] Métricas da Sentinela contra o gabarito do simulador na tela.

## P2: se sobrar tempo

- [ ] Verificação pós-conserto pelos ônibus (fecha ou reabre).
- [ ] Replanejamento com chamado urgente no meio do dia.
- [ ] Painel de equidade por bairro (origem dos chamados).
- [ ] Fila real do 1746 pelo BigQuery.
- [ ] Canal Telegram para o cidadão mandar foto.

## Ordem de corte se atrasar

1. Corta o P2 inteiro.
2. Roteirizador fica só no vizinho mais próximo (sem OR-Tools).
3. Restrições em linguagem natural viram botões fixos.
4. Câmera do ônibus sai; a Sentinela fica com vibração + foto do cidadão.

**Nunca cortar:** os três portões humanos, o selo SIMULADO e o deploy.

## Definição de pronto de cada item

Teste rodando sem rede, funcionando no deploy e com um caminho no README que o jurado consegue repetir.

Ver também: [[Tickets do time]], [[Roteiro da demo]].
