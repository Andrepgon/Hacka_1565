---
tags: [olho-na-pista, fluxo]
---

# Fluxo ponta a ponta

Voltar para [[00 - Início]].

## Do sinal ao conserto

```mermaid
flowchart TD
    C[Cidadão: foto + localização] --> S
    A[Ônibus: pico no acelerômetro + GPS] --> S
    K[Ônibus: imagem da câmera] --> S
    S{{Agente 1: Sentinela}}
    S -->|alta confiança| N[Chamado aberto]
    S -->|já existe chamado a até 30 m| E[Evidência anexada ao chamado existente]
    S -->|confiança média| R[Fila de revisão]
    S -->|baixa confiança| D[Descartado, com motivo]
    S -->|via concedida, federal ou obra de concessionária| X[Encaminhado ao responsável]
    R -->|operador confirma| N
    R -->|operador descarta| D
    N --> P{{Agente 2: Planejador}}
    P --> PA[Proposta de agenda da semana]
    PA -->|gestor aprova| AG[Agenda aprovada]
    PA -->|gestor ajusta| P
    AG --> T{{Agente 3: Roteirizador}}
    T --> RO[Rota do dia por equipe]
    RO --> EX[Equipe executa e dá baixa com foto]
    EX --> V{{Sentinela verifica}}
    V -->|ônibus passam sem pico| F[Chamado fechado]
    V -->|pico continua| RE[Sugere reabrir]
    RE --> N
```

## Estados de um chamado

```mermaid
stateDiagram-v2
    [*] --> em_revisao: confiança média
    [*] --> aberto: confiança alta
    em_revisao --> aberto: operador confirma
    em_revisao --> descartado: operador descarta
    [*] --> encaminhado: não é da Seconserva
    aberto --> agendado: agenda aprovada
    agendado --> em_rota: rota do dia iniciada
    em_rota --> reparado: equipe dá baixa
    em_rota --> aberto: não executado (motivo)
    reparado --> verificado: ônibus sem pico
    reparado --> reaberto: pico continua
    reaberto --> agendado
    verificado --> [*]
```

## Onde entra o humano

| Momento | Quem | Botões | O que fica registrado |
|---|---|---|---|
| Evidência duvidosa | Operador de triagem | Confirmar, Descartar | Decisão, motivo, quem, quando. O descarte de uma lombada vira item da lista de falsos positivos conhecidos |
| Agenda da semana | Gestor | Aprovar, Ajustar | Versão da agenda, restrições pedidas, quem aprovou |
| Rota do dia | Encarregado | Iniciar, Reparado (foto), Não executado (motivo) | Horário de cada baixa, foto, motivo |

Detalhes em [[Decisões humanas e auditoria]].

## Linha do tempo de um chamado (exemplo)

1. 09:12 — Linha 629 passa na Rua X a 32 km/h e registra pico de 1,4 g. **SIMULADO**
2. 09:40 e 10:05 — Mais dois ônibus de linhas diferentes registram pico a até 12 m.
3. 10:05 — Sentinela agrupa os 3 eventos, faz o geocoding do trecho (logradouro e bairro), confere que não há chamado aberto a 30 m e que a via é municipal. Abre o chamado com prazo em 6 dias úteis.
4. 10:30 — Planejador recalcula a prioridade: 4 linhas de ônibus passam no trecho (GTFS).
5. Seg 08:00 — Gestor aprova a agenda. O chamado entra na quarta-feira, equipe 2.
6. Qua 07:30 — Roteirizador põe o chamado como 3ª parada, antes do pico da tarde.
7. Qua 10:20 — Encarregado dá baixa com foto.
8. Qua 14:00 — Cinco ônibus passam sem pico. Chamado verificado.

Ver também: [[Modelo de dados]], [[Arquitetura técnica]].
