---
tags: [olho-na-pista, pre-dado, esquematica]
status: proposta v0 (28/11/2026)
---

# Nascimento do dado (pré-dado)

Voltar para [[00 - Início]]. Glossário em [[CONTEXT]]. A linha entregue: [[Tabela ocorrencias (contrato pré → pós)]]. Evidências: [[Tabelas de evidência (capturas e eventos_sinal)]].

> [!abstract] Em uma frase
> O ônibus anda, a câmera e o acelerômetro registram, detectores **sem LLM** acham o que foge do normal, o **agente de percepção** junta tudo por lugar e por tipo e, no fim do dia, escreve **uma linha de Ocorrência no Postgres**. Daí para frente é o pós-dado.

## 1. Visão geral

```mermaid
flowchart LR
    subgraph MUNDO["1. Mundo - SIMULADO, com gabarito"]
        R["Trajeto real de uma linha<br/>GPS da SMTR"]
        G["Gabarito: problemas escondidos<br/>buraco, alagamento, árvore, lixo"]
        SEM["Semáforos<br/>OpenStreetMap"]
    end
    subgraph BUS["2. Sensores do ônibus - SIMULADOS"]
        CAM["Câmera frontal<br/>1 quadro a cada ~20 m"]
        ACC["Acelerômetro<br/>vertical e lateral"]
        GPS["GPS + velocidade"]
    end
    subgraph PERC["3. Percepção - código e modelos, sem LLM"]
        SIG["Detector de sinal<br/>compara com o normal do trecho"]
        VIS["Detector de visão<br/>CLIP + RF-DETR"]
        AG{{"Agente de percepção"}}
    end
    subgraph PG["4. Postgres - fim do dia"]
        OC[("ocorrencias")]
        CA[("capturas")]
        EV[("eventos_sinal")]
    end
    POS[["Pós-dado<br/>agente LLM de julgamento"]]

    R --> GPS
    G --> ACC
    G --> CAM
    SEM --> GPS
    ACC --> SIG
    GPS --> SIG
    CAM --> VIS
    SIG -->|"evento de sinal"| AG
    VIS -->|"detecção"| AG
    AG -->|"pede os quadros do ponto"| VIS
    AG -->|"agrupa por lugar e tipo, dá score"| OC
    AG --> CA
    AG --> EV
    OC --> POS
    POS -.->|"pede imagem ou dado pelo id"| CA
    POS -.-> EV
```

**O que é simulado e o que é real**
- **Simulado (com gabarito):** onde estão os problemas, a série do acelerômetro e quais imagens a câmera "tira".
- **Real (roda ao vivo no deploy):** detector de sinal, detector de visão, agente de percepção, regras e escrita no Postgres. Mudou o gabarito, muda o resultado.

## 2. O "eixo XY" do acelerômetro

O agente olha cada trecho de rua como um gráfico: **X = metros ao longo do trajeto**, **Y = intensidade do sinal**. Ele conhece o **normal do trecho** (todas as passagens anteriores) e marca o que foge dele.

```
aceleração vertical (g)
1,5 |                       █  ← buraco: 7 de 9 passagens no mesmo metro
1,0 |        ·              █
0,5 |~~~~~~~~~~~~~~~~~~~~~~~█~~~~~~~~~~~~~  faixa normal do trecho
0,0 +---------------------------------------------► metros no trajeto
             ↑ pico isolado (1 passagem): ruído, descartado
```

## 3. O que cada sensor percebe

| Sinal | Padrão que o código procura | Tipo de evento | Pode ser |
|---|---|---|---|
| Acelerômetro vertical | Pico curto (< 0,3 s) acima do normal do trecho, a mais de 15 km/h | `impacto_vertical` | Buraco, tampão afundado, remendo ruim (lombadas conhecidas são filtradas) |
| Acelerômetro lateral | Guinada no mesmo ponto em várias passagens | `desvio_lateral` | Algo na pista: buraco grande, entulho, árvore caída |
| Velocidade (GPS) | Trecho normalmente rápido fica lento, com freada antes | `lentidao_anomala` | Alagamento, obstáculo, árvore caída |
| Velocidade no cruzamento | Horas sem nenhuma parada, em todas as direções | `semaforo_sem_parada` | Semáforo apagado ou piscando |
| Velocidade no cruzamento | Paradas muito mais longas que o normal | `semaforo_parada_longa` | Semáforo travado |
| Câmera frontal | Um dos ~20 tipos visíveis da rua | detecção | Buraco, lixo, entulho, alagamento, árvore, poste, fio, faixa apagada… |

> [!info] Por que os dois
> O acelerômetro sabe **que** tem algo ali, mas não **o quê**. A câmera sabe o quê, mas erra com sombra e poça. Quando os dois concordam no mesmo ponto, o sinal é forte.

Fora do escopo: ônibus avançando sinal (conduta do motorista, assunto do DMS e da SMTR), pessoas e placas de carro.

## 4. Uma passagem sobre um buraco

```mermaid
sequenceDiagram
    participant B as Ônibus (simulado)
    participant S as Detector de sinal
    participant A as Agente de percepção
    participant V as Detector de visão
    participant DB as Postgres
    B->>S: série do acelerômetro e velocidade
    S->>A: impacto vertical 1,3 g no metro 4.210
    A->>A: já existe grupo a até 15 m? sim, 2 passagens
    A->>V: pede os quadros dos 2 s em volta
    V-->>A: buraco, confiança 0,84
    A->>A: 3 passagens, 2 ônibus, câmera concorda, passa no filtro
    Note over A,DB: no fim do dia
    A->>DB: grava ou atualiza a linha em ocorrencias
```

## 5. Como vira uma linha (regras do agente de percepção)

1. **Lugar:** posição ajustada à rua. Tudo do mesmo tipo a até **15 m** é um grupo (alagamento usa 50 m).
2. **Tipo:** buraco e lixo no mesmo lugar são **duas** ocorrências.
3. **Filtro para virar linha** (basta um):
   - ≥ 3 passagens com sinal, de ≥ 2 ônibus diferentes;
   - câmera com confiança ≥ 0,7 em ≥ 2 quadros;
   - acelerômetro e câmera concordando no mesmo ponto.
4. **Pedir a imagem:** se o sinal marcou um ponto e nenhum quadro dali foi analisado, o agente busca os quadros daqueles segundos e roda a visão. Na vida real é pedir o vídeo do gravador do ônibus.
5. **Score** de 0 a 1, pela fórmula com pesos visíveis do contrato (fração de passagens com sinal, ônibus distintos, linhas distintas, confiança da visão), mais um **motivo** em uma frase ("7 de 9 passagens com impacto vertical; câmera viu buraco em 3 quadros").
6. **Velocidade:** abaixo de 15 km/h o pico é freada, não buraco (`velocidade_media_kmh`).

## 6. A linha ao longo dos dias

O `id` é estável: o mesmo buraco mantém o mesmo id entre os dias, e a foto de cada dia vai para `ocorrencias_historico`. Estados, como no contrato:

```mermaid
stateDiagram-v2
    [*] --> nova: passou no filtro
    nova --> persistente: N passagens com sinal
    persistente --> em_verificacao: chamado reparado, pós-dado
    em_verificacao --> sumiu: 5 ou mais passagens sem sinal
    em_verificacao --> persistente: sinal continua
    nova --> descartada
```

O pré-dado mantém as contagens (`passagens_sem_sinal_desde_reparo`, `ultima_passagem_em`). Quem muda para `em_verificacao`, fecha ou reabre o chamado é o pós-dado.

## 7. Onde termina o pré-dado

- Entrega: linhas em `ocorrencias` ([[Tabela ocorrencias (contrato pré → pós)]]) + evidências em `capturas` e `eventos_sinal` ([[Tabelas de evidência (capturas e eventos_sinal)]]).
- O pós-dado lê o que mudou no dia, julga com o LLM e pode pedir a imagem ou a série pelo id.
- O pré-dado **não** abre chamado e **não** decide prioridade.

Ver também: [[V0 da apresentação do pré-dado]], [[Decisões em aberto do pré-dado]], [[Câmeras e sensores dos ônibus]].
