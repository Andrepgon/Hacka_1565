-- Tables the pre-dado writes. `ocorrencias` and `ocorrencias_historico` follow the vault note
-- "Tabela ocorrencias (contrato pré → pós)"; `capturas` and `eventos_sinal` follow
-- "Tabelas de evidência (capturas e eventos_sinal)". Safe to run more than once.
CREATE EXTENSION IF NOT EXISTS postgis;

DO $$ BEGIN
  CREATE TYPE status_ocorrencia AS ENUM ('nova', 'persistente', 'em_verificacao', 'sumiu', 'descartada');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE evento_sinal_tipo AS ENUM
    ('impacto_vertical', 'desvio_lateral', 'lentidao_anomala', 'semaforo_sem_parada', 'semaforo_parada_longa');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS ocorrencias (
  id                    text PRIMARY KEY,
  status                status_ocorrencia NOT NULL DEFAULT 'nova',
  subtipo_id            int,
  subtipo               text NOT NULL,
  categoria             text NOT NULL,
  orgao_sugerido        text NOT NULL,
  chamado_id            text,
  protocolo_1746        text,
  geom                  geography(Point, 4326) NOT NULL,
  lat                   double precision NOT NULL,
  lon                   double precision NOT NULL,
  raio_m                real NOT NULL DEFAULT 15,
  logradouro            text,
  bairro                text,
  ap                    text,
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
  motivo                text NOT NULL,
  evidencias            jsonb NOT NULL DEFAULT '{}',
  imagem_principal_url  text,
  primeira_vez_em       timestamptz NOT NULL,
  ultima_vez_em         timestamptz NOT NULL,
  ultima_passagem_em    timestamptz,
  simulado              boolean NOT NULL DEFAULT false,
  versao_pipeline       text NOT NULL
);
CREATE INDEX IF NOT EXISTS ocorrencias_geom_idx   ON ocorrencias USING gist (geom);
CREATE INDEX IF NOT EXISTS ocorrencias_status_idx ON ocorrencias (status);

CREATE TABLE IF NOT EXISTS ocorrencias_historico (
  ocorrencia_id       text REFERENCES ocorrencias(id),
  data_referencia     date NOT NULL,
  status              status_ocorrencia NOT NULL,
  passagens_total     int,
  passagens_com_sinal int,
  score               real,
  PRIMARY KEY (ocorrencia_id, data_referencia)
);

CREATE TABLE IF NOT EXISTS capturas (
  id_captura          text PRIMARY KEY,
  id_viagem           text NOT NULL,
  id_veiculo          text NOT NULL,
  id_linha            text NOT NULL,
  captura_datahora    timestamptz NOT NULL,
  geom                geography(Point, 4326) NOT NULL,
  latitude            double precision NOT NULL,
  longitude           double precision NOT NULL,
  posicao_m           real,
  velocidade_kmh      real,
  camera_tipo         text NOT NULL DEFAULT 'frontal',
  imagem_url          text NOT NULL,
  imagem_credito      text,
  deteccoes           jsonb NOT NULL DEFAULT '[]',
  motivo_analise      text,
  simulado_indicador  boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS capturas_geom_idx     ON capturas USING gist (geom);
CREATE INDEX IF NOT EXISTS capturas_datahora_idx ON capturas (captura_datahora);

CREATE TABLE IF NOT EXISTS eventos_sinal (
  id_evento           text PRIMARY KEY,
  id_viagem           text NOT NULL,
  id_veiculo          text NOT NULL,
  id_linha            text NOT NULL,
  evento_datahora     timestamptz NOT NULL,
  geom                geography(Point, 4326) NOT NULL,
  latitude            double precision NOT NULL,
  longitude           double precision NOT NULL,
  posicao_m           real,
  velocidade_kmh      real,
  evento_tipo         evento_sinal_tipo NOT NULL,
  intensidade_valor   real,
  janela_serie        jsonb,
  simulado_indicador  boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS eventos_sinal_geom_idx     ON eventos_sinal USING gist (geom);
CREATE INDEX IF NOT EXISTS eventos_sinal_datahora_idx ON eventos_sinal (evento_datahora);
