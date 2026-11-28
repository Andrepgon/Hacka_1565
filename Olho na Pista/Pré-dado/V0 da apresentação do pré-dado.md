---
tags: [olho-na-pista, pre-dado, demo]
status: proposta v0 (28/11/2026)
---

# V0 da apresentação do pré-dado

Voltar para [[00 - Nascimento do dado]].

Não há câmera nem sensor de verdade num ônibus. A V0 mostra o **mundo simulado** e a **percepção real** rodando em cima dele.

## Tela 1 — Uma viagem

```
┌──────────────────────────────────────────────┬────────────────────────────┐
│  Esquema da rua (vista de cima)              │  Câmera frontal            │
│  ──────────🚌────────●─────────■──────►      │  [quadro atual]            │
│            ônibus    buraco    semáforo      │  caixa: buraco 0,84        │
│                                              │                            │
├──────────────────────────────────────────────┤  Log do agente             │
│  Gráfico XY: aceleração vertical × metros    │  09:12 pico 1,3 g, m 4.210 │
│  ~~~~~~~~~~~~~~█~~~~~~~~~~~~~ faixa normal   │  → pedi os quadros (2 s)   │
│                ▲ evento                      │  → visão: buraco 0,84      │
│                                              │  → somado à OC-0042 (3ª)   │
└──────────────────────────────────────────────┴────────────────────────────┘
   [ Rodar viagem ]  linha ___   velocidade 1× / 10× / 60×        SIMULADO
```

- O ônibus anda no trajeto real da linha (GPS da SMTR).
- O gráfico XY rola junto, com a faixa do normal do trecho e os eventos marcados.
- Cada quadro da câmera aparece com a caixa e o tipo quando o detector vê algo, e com "nada" quando não vê.
- O log mostra as decisões do agente de percepção em linguagem simples.

## Tela 2 — Fim do dia

- Botão **Fechar o dia**: roda o agente sobre todas as viagens simuladas do dia.
- As linhas aparecem numa tabela que espelha `ocorrencias` no Postgres, com status `nova`, `persistente` ou `sumiu`.
- As ocorrências viram pontos no mapa, numa camada nova por cima do mapa de chamados por bairro que o time já fez.
- Placar contra o gabarito: problemas achados, problemas perdidos e alarmes falsos.

## Tela 3 (opcional) — Gabarito

- Mostra onde o simulador escondeu os problemas.
- Permite mudar o gabarito e rodar de novo, o que prova que o resultado não está fixo no código.

## Roteiro de 1 minuto no pitch

1. "Todo ônibus tem câmera e acelerômetro." Aperta **Rodar viagem**.
2. O gráfico mostra o pico; o agente pede a imagem; a câmera confirma o buraco.
3. Aperta **Fechar o dia**: aparecem as linhas no Postgres.
4. "Daqui o agente de julgamento do pós-dado assume."

Ver também: [[Decisões em aberto do pré-dado]].
