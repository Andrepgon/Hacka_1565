---
tags: [olho-na-pista, pre-dado, contrato]
status: proposta v0 (28/11/2026)
---

# Tabelas de evidência: `capturas` e `eventos_sinal`

Voltar para [[00 - Nascimento do dado]].

A linha principal é a `ocorrencias`, definida em [[Tabela ocorrencias (contrato pré → pós)]]: **aquela nota é a fonte da verdade**. O campo `ocorrencias.evidencias` guarda ids. Esta nota define as duas tabelas para onde esses ids apontam. É nelas que o pós-dado "pede a imagem ou o dado".

O pré-dado é o único que escreve nas três tabelas. O pós-dado só lê.

## SQL (proposta, mesmo padrão PostGIS da `ocorrencias`)

```sql
CREATE TABLE capturas (
  id               text PRIMARY KEY,               -- CAP-...
  veiculo_id       text NOT NULL,
  linha            text NOT NULL,
  ts               timestamptz NOT NULL,
  geom             geography(Point, 4326) NOT NULL,
  lat              double precision NOT NULL,
  lon              double precision NOT NULL,
  velocidade_kmh   real,
  camera           text NOT NULL DEFAULT 'frontal',
  imagem_url       text NOT NULL,                  -- só recorte borrado (LGPD)
  imagem_credito   text,                           -- autor + licença (bancos abertos)
  deteccoes        jsonb NOT NULL DEFAULT '[]',    -- [{subtipo_id, confianca, bbox, modelo}]
  simulado         boolean NOT NULL DEFAULT false
);
CREATE INDEX capturas_geom_idx ON capturas USING gist (geom);
CREATE INDEX capturas_ts_idx   ON capturas (ts);

CREATE TYPE tipo_evento_sinal AS ENUM
  ('impacto_vertical', 'desvio_lateral', 'lentidao_anomala',
   'semaforo_sem_parada', 'semaforo_parada_longa');

CREATE TABLE eventos_sinal (
  id               text PRIMARY KEY,               -- EVS-...
  veiculo_id       text NOT NULL,
  linha            text NOT NULL,
  ts               timestamptz NOT NULL,
  geom             geography(Point, 4326) NOT NULL,
  lat              double precision NOT NULL,
  lon              double precision NOT NULL,
  velocidade_kmh   real,
  tipo             tipo_evento_sinal NOT NULL,
  intensidade      real,                           -- g (impacto, desvio) ou segundos (semáforo)
  janela           jsonb,                          -- trecho da série em volta do evento
  simulado         boolean NOT NULL DEFAULT false
);
CREATE INDEX eventos_sinal_geom_idx ON eventos_sinal USING gist (geom);
CREATE INDEX eventos_sinal_ts_idx   ON eventos_sinal (ts);
```

## Formato de `ocorrencias.evidencias` (proposta)

```json
{"capturas": ["CAP-...", "CAP-..."], "eventos": ["EVS-...", "EVS-..."]}
```

Hoje o CSV sintético guarda também `chamado_sintetico_relacionado`. Combinar com o dono do contrato se o formato fica um objeto (como acima) ou uma lista simples.

## Pendências

- O idioma das colunas ainda está em aberto (ajuste 10 do contrato). Aqui segue o português, como a `ocorrencias`.
- O CSV sintético de `ocorrencias` não tem ainda as linhas de `capturas` e `eventos_sinal` que os ids apontam.
