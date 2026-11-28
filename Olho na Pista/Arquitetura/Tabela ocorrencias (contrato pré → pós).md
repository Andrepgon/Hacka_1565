---
tags: [olho-na-pista, arquitetura, contrato, pos-dado]
status: proposta para revisão do André
data: 2026-11-28
---

# Tabela `ocorrencias`: contrato entre pré-dado e pós-dado

Voltar para [[00 - Início]]. Base: proposta do André no grupo. Relaciona-se com [[Modelo de dados]] e [[Decisão - 1746 ou Conservação direto]].

**Papel:** é a linha que o **pós-dado lê**. Ela fica entre o `Event` (sinal bruto) e o `Ticket` (chamado): agrupa as passagens num mesmo ponto.

## Ajustes em relação à proposta original

| # | Ajuste | Por quê | Bloqueia o pós-dado? |
|---|---|---|---|
| 1 | `chamado_id` + `protocolo_1746` | Sem eles não há o que fechar ou reabrir | **Sim** |
| 2 | `passagens_sem_sinal_desde_reparo`, `ultima_passagem_em` | "Sumiu" pode ser conserto ou falta de ônibus. Só vira `sumiu` com **N ≥ 5** passagens sem sinal | **Sim** |
| 3 | `id` **estável** (mesmo buraco = mesmo id) + tabela `ocorrencias_historico` por dia | O `data_referencia` no id quebra o rastreio entre os dias | **Sim** |
| 4 | `geom geography(Point)` + índice GiST | "Mesmo buraco?" vira `ST_DWithin(geom, ponto, raio_m)` | Não |
| 5 | `fontes` vira contagens (`passagens_com_accel`, `passagens_com_camera`) | Confirmação cruzada sem perder informação | Não |
| 6 | `velocidade_media_kmh` | Abaixo de 15 km/h, o pico é frenagem | Não |
| 7 | Fórmula do `score` escrita (abaixo) | O jurado vai perguntar | Não |
| 8 | `orgao_sugerido` vem da **regra de jurisdição**, que sobrescreve o catálogo | Linha Amarela → Lamsa, federal → DNIT, galho → Comlurb, acidente → COR | Não |
| 9 | `imagem_principal_url` aponta **só para o recorte borrado** | LGPD | Não |
| 10 | Idioma: **colunas em português** nesta tabela | O [[Modelo de dados]] está em inglês. **Decidir um só** antes de codar | — |

## Estados

```
nova ──(N passagens com sinal)──▶ persistente ──(chamado reparado)──▶ em_verificacao
em_verificacao ──(≥5 passagens sem sinal)──▶ sumiu      → pós-dado FECHA o chamado
em_verificacao ──(sinal continua)─────────▶ persistente → pós-dado REABRE com evidência
```

## Score (proposta, pesos visíveis)

```
score = 0,35·(passagens_com_sinal / passagens_total)
      + 0,25·min(veiculos_distintos / 5, 1)
      + 0,15·min(linhas_distintas / 3, 1)
      + 0,25·confianca_visao        (0 se não houver câmera)
```
Faixas (`backend/app/pos_dado/agente.py`, constantes `SCORE_ALTO`, `VEICULOS_ALTO`, `SCORE_MEDIO`):

| Faixa | Condição | O agente pode | Padrão |
|---|---|---|---|
| alta | `score ≥ 0,75` e `veiculos_distintos ≥ 3` | abrir chamado ou mandar ao operador | abrir chamado |
| média | `score ≥ 0,45` (inclui ≥ 0,75 com menos de 3 ônibus) | só mandar ao operador | operador |
| baixa | `score < 0,45` | descartar ou mandar ao operador | descartar |

Antes da faixa vem a duplicata: se `chamados_proximos` acha um chamado aberto a até 30 m, a ação vira `anexar`.

## SQL (Postgres + PostGIS)

```sql
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TYPE status_ocorrencia AS ENUM
  ('nova', 'persistente', 'em_verificacao', 'sumiu', 'descartada');

CREATE TABLE ocorrencias (
  id                    text PRIMARY KEY,               -- estável: OC-0042
  status                status_ocorrencia NOT NULL DEFAULT 'nova',
  subtipo_id            int,
  subtipo               text NOT NULL,                  -- catálogo do 1746
  categoria             text NOT NULL,
  orgao_sugerido        text NOT NULL,                  -- regra de jurisdição
  chamado_id            text,                           -- Ticket do produto
  protocolo_1746        text,                           -- simulado na demo
  geom                  geography(Point, 4326) NOT NULL,
  lat                   double precision NOT NULL,
  lon                   double precision NOT NULL,
  raio_m                real NOT NULL DEFAULT 15,
  logradouro            text, bairro text, ap text,
  passagens_total       int NOT NULL DEFAULT 0,
  passagens_com_sinal   int NOT NULL DEFAULT 0,
  passagens_com_accel   int NOT NULL DEFAULT 0,
  passagens_com_camera  int NOT NULL DEFAULT 0,
  passagens_sem_sinal_desde_reparo int NOT NULL DEFAULT 0,
  veiculos_distintos    int NOT NULL DEFAULT 0,
  linhas_distintas      int NOT NULL DEFAULT 0,
  velocidade_media_kmh  real,
  confianca_visao       real CHECK (confianca_visao BETWEEN 0 AND 1),
  intensidade_sinal_g   real,
  score                 real CHECK (score BETWEEN 0 AND 1),
  motivo                text NOT NULL,                  -- frase legível
  evidencias            jsonb NOT NULL DEFAULT '[]',    -- ids de eventos e capturas
  imagem_principal_url  text,                           -- só recorte borrado
  primeira_vez_em       timestamptz NOT NULL,
  ultima_vez_em         timestamptz NOT NULL,
  ultima_passagem_em    timestamptz,
  simulado              boolean NOT NULL DEFAULT false,
  versao_pipeline       text NOT NULL
);
CREATE INDEX ocorrencias_geom_idx   ON ocorrencias USING gist (geom);
CREATE INDEX ocorrencias_status_idx ON ocorrencias (status);

CREATE TABLE ocorrencias_historico (     -- uma foto por dia, para o painel e auditoria
  ocorrencia_id   text REFERENCES ocorrencias(id),
  data_referencia date NOT NULL,
  status          status_ocorrencia NOT NULL,
  passagens_total int, passagens_com_sinal int, score real,
  PRIMARY KEY (ocorrencia_id, data_referencia)
);
```

## O que o pós-dado faz com ela
1. Lê as ocorrências com `chamado_id` cujo chamado está `reparado`.
2. Conta as passagens a partir do reparo: **sem sinal ≥ 5** → `sumiu` → fecha o chamado (Decision `close_ticket`). **Com sinal** → `persistente` → reabre (Decision `reopen`), com as evidências.
3. Cada decisão vai para `decisions` com o motivo.
