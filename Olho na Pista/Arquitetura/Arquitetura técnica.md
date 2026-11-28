---
tags: [olho-na-pista, arquitetura]
---

# Arquitetura técnica

Voltar para [[00 - Início]].

## Base

O produto nasce dos templates do hackathon (repositório novo, criado no dia):

- **Backend:** FastAPI + LangGraph, Python 3.12 com `uv`.
- **Front:** React 19 + Vite + TypeScript, mapa com MapLibre.
- **Deploy:** uma imagem Docker no Railway (front e backend na mesma origem).
- **Banco:** SQLite para começar, ou Postgres do Supabase.
- **LLM:** um único ponto de chamada (`app.llm.call_model`), usado também para visão. Nenhum outro módulo importa o SDK do provedor.

## Componentes

```mermaid
flowchart LR
    subgraph Front
        M[Mapa de chamados]
        AGF[Agenda da semana]
        RF[Rota do dia]
        SIM[Simulador de frota]
    end
    subgraph Backend
        EV[POST /api/eventos/onibus]
        CI[POST /api/chamados]
        SEN[Sentinela: laço de ferramentas]
        CHAT[POST /api/chat: grafo do gestor]
        PL[Ferramentas do Planejador]
        RT[Ferramentas do Roteirizador]
        COM[commit.py: único lugar que grava]
        DB[(Chamados, agenda, rotas, decisões)]
        GEO[(Cache: logradouros, DNIT, GTFS)]
    end
    SIM --> EV
    M --> CI
    EV --> SEN
    CI --> SEN
    SEN --> COM
    AGF --> CHAT
    RF --> CHAT
    CHAT --> PL
    CHAT --> RT
    PL --> COM
    RT --> COM
    COM --> DB
    SEN --> GEO
    PL --> GEO
    RT --> GEO
```

## Como os três agentes cabem no template

| Agente | Disparo | Peça do template | Onde grava |
|---|---|---|---|
| Sentinela | Evento (ônibus ou cidadão), sem chat | `run_agent_loop` com prompt e ferramentas próprios, teto `AGENT_MAX_ROUNDS` | Alta confiança abre direto no banco do produto. Média vai para a fila e só grava com o `confirm` do operador |
| Planejador | Chat do gestor | Grafo `scope → understand → agent / propose / confirm` com as ferramentas de agenda | `approve_schedule` depois do `confirm` |
| Roteirizador | Chat do gestor ou botão "Rota de hoje" | Mesmo grafo, ferramentas de rota | `approve_route` e baixas da equipe |

> [!question] Decisão a tomar
> A regra da base diz que nada é gravado fora do chat sem `confirm`. A Sentinela abrir chamado sozinha quando a confiança é alta é uma exceção consciente. Ela grava no banco do próprio produto, não no 1746. Registrar isso no README e nos testes.

## Endpoints novos (proposta)

| Método e rota | Faz |
|---|---|
| `POST /api/eventos/onibus` | Recebe pico de vibração ou imagem do ônibus (o simulador usa este) |
| `POST /api/chamados` | Cidadão manda foto + localização (multipart) |
| `GET /api/chamados?status=&bbox=` | Lista para o mapa |
| `POST /api/chamados/{id}/revisao` | Operador confirma ou descarta |
| `GET /api/agenda?semana=` | Agenda proposta ou aprovada |
| `GET /api/rotas?data=&equipe=` | Rota do dia |
| `POST /api/rotas/{id}/paradas/{n}/baixa` | Encarregado dá baixa (foto ou motivo) |
| `POST /api/simulador/rodar` | Roda N minutos de frota simulada |
| `POST /api/chat` | Já existe: conversa do gestor com Planejador e Roteirizador |

## Contrato (o que muda)

- **Mapa:** `tool.display` já desenha `points`, `table` e `cards`, o suficiente para chamados, agenda e paradas.
- **Linha da rota:** não existe chave para linhas. Ou se cria `lines` (muda backend, front e contrato juntos, com um dono só), ou fica com pontos numerados.
- **Estado do chamado:** o front lê pelos endpoints REST acima. O SSE continua só para o chat.

## Pastas propostas no produto

```
backend/app/
  sentinela/        pipeline do evento, regras de confiança, verificação pós-conserto
  planning/         pontuação, dias úteis, montagem da agenda
  routing/          matriz de distâncias, OR-Tools, plano B
  sim/              simulador de frota (replay de GPS + buracos escondidos)
  geo/              logradouros, DNIT, GTFS (cache local)
  tools/            ferramentas registradas com @tool (ver nota de ferramentas)
  agent/commit.py   COMMIT_HANDLERS: open_ticket, review_evidence, approve_schedule, approve_route, close_ticket
backend/data/       recortes: gtfs, logradouros da área da demo, falsos positivos conhecidos
front/src/pages/    Chamados, Agenda, Rota, Simulador
```

## Sequência de um pico de vibração

```mermaid
sequenceDiagram
    participant Bus as Ônibus (simulado)
    participant API as /api/eventos/onibus
    participant S as Sentinela
    participant T as Ferramentas
    participant DB as Banco
    Bus->>API: pico 1,4 g, 32 km/h, lat/lon, linha
    API->>S: novo evento
    S->>T: reverse_geocode_street
    S->>T: cluster_vibration_events
    T-->>S: 3 ônibus, 2 linhas, raio 12 m
    S->>T: find_nearby_tickets (30 m)
    T-->>S: nenhum
    S->>T: check_road_jurisdiction
    T-->>S: municipal, Seconserva, 6 dias úteis
    S->>DB: abre chamado (confiança alta), registra decisão e motivo
```

Ver também: [[Ferramentas dos agentes]], [[Modelo de dados]], [[Decisões humanas e auditoria]].
