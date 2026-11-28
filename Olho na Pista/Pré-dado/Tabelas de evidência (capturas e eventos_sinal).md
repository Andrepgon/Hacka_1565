---
tags: [olho-na-pista, pre-dado, contrato]
status: proposta v0 (28/11/2026)
---

# Tabelas de evidência: `capturas` e `eventos_sinal`

Voltar para [[00 - Nascimento do dado]].

A linha principal é a `ocorrencias`, definida em [[Tabela ocorrencias (contrato pré → pós)]]: **aquela nota é a fonte da verdade**. O campo `ocorrencias.evidencias` guarda ids. Esta nota define as duas tabelas para onde esses ids apontam. É nelas que o pós-dado "pede a imagem ou o dado".

O pré-dado é o único que escreve nas três tabelas. O pós-dado só lê.

## SQL (proposta, mesmo padrão PostGIS da `ocorrencias`)

Nomes de coluna no padrão do Data Lake da Prefeitura (decisão 1 de [[Sistemas da Prefeitura (stack)]]): `[id_][entidade_]dimensao[_unidade]`, minúsculas, sem acento.

```sql
CREATE TABLE capturas (
  id_captura          text PRIMARY KEY,           -- CAP-...
  id_veiculo          text NOT NULL,
  id_linha            text NOT NULL,
  captura_datahora    timestamptz NOT NULL,
  geom                geography(Point, 4326) NOT NULL,
  latitude            double precision NOT NULL,
  longitude           double precision NOT NULL,
  velocidade_kmh      real,
  camera_tipo         text NOT NULL DEFAULT 'frontal',
  imagem_url          text NOT NULL,              -- só recorte borrado (LGPD)
  imagem_credito      text,                       -- autor + licença (bancos abertos)
  deteccoes           jsonb NOT NULL DEFAULT '[]', -- [{id_subtipo, confianca_proporcao, bbox, modelo_nome}]
  simulado_indicador  boolean NOT NULL DEFAULT false
);
CREATE INDEX capturas_geom_idx     ON capturas USING gist (geom);
CREATE INDEX capturas_datahora_idx ON capturas (captura_datahora);

CREATE TYPE evento_sinal_tipo AS ENUM
  ('impacto_vertical', 'desvio_lateral', 'lentidao_anomala',
   'semaforo_sem_parada', 'semaforo_parada_longa');

CREATE TABLE eventos_sinal (
  id_evento           text PRIMARY KEY,           -- EVS-...
  id_veiculo          text NOT NULL,
  id_linha            text NOT NULL,
  evento_datahora     timestamptz NOT NULL,
  geom                geography(Point, 4326) NOT NULL,
  latitude            double precision NOT NULL,
  longitude           double precision NOT NULL,
  velocidade_kmh      real,
  evento_tipo         evento_sinal_tipo NOT NULL,
  intensidade_valor   real,                       -- g (impacto, desvio) ou segundos (semáforo)
  janela_serie        jsonb,                      -- trecho da série em volta do evento
  simulado_indicador  boolean NOT NULL DEFAULT false
);
CREATE INDEX eventos_sinal_geom_idx     ON eventos_sinal USING gist (geom);
CREATE INDEX eventos_sinal_datahora_idx ON eventos_sinal (evento_datahora);
```

## Formato de `ocorrencias.evidencias` (proposta)

```json
{"capturas": ["CAP-...", "CAP-..."], "eventos": ["EVS-...", "EVS-..."]}
```

Hoje o CSV sintético guarda também `chamado_sintetico_relacionado`. Combinar com o dono do contrato se o formato fica um objeto (como acima) ou uma lista simples.

## Pendências

- Idioma decidido: português no padrão do Data Lake. A `ocorrencias` do contrato ainda usa os nomes antigos (`passagens_total`, `simulado`…) e precisa ser renomeada pelo dono do contrato no mesmo padrão.
- O CSV sintético de `ocorrencias` não tem ainda as linhas de `capturas` e `eventos_sinal` que os ids apontam.
