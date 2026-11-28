# ⚠️ DADOS 100% SINTÉTICOS — NADA AQUI É MEDIÇÃO REAL

## Arquivo principal: `ocorrencias_SINTETICAS.csv.gz` (100.000 linhas) — tabela `ocorrencias` do pós-dado
Todas as linhas têm `simulado = true`. Passagens, sinais, confiança, evidências e URLs de imagem são **inventados**
(`https://simulado.invalid/...` não existe). Gerado por `gerar_ocorrencias.py` (semente fixa, reprodutível).

| Coluna | Como foi simulado |
|---|---|
| `id` | `OC-AAAAMMDD-NNNN` (data da `primeira_vez_em` + sequencial do dia) |
| `data_referencia`, `status` | estado na última rodada: `nova` (vista nos últimos 2 dias), `persistente` (ainda vista), `sumiu` (deixou de ser vista; `data_referencia` = rodada seguinte à última vez). Snapshot em 2026-11-28 |
| `subtipo_id`, `subtipo`, `categoria`, `orgao_sugerido` | catálogo aproximado (`*_catalogo_APROXIMADO.csv`) — 60 subtipos observáveis da via |
| `lat`, `lon`, `logradouro`, `bairro`, `ap` | ⚠️ **posição APROXIMADA sintética** (centroide do bairro + ruído; rua inventada). **NÃO** vem da camada oficial de ruas da Prefeitura — falta fazer o join com a camada oficial (ex.: "logradouros" do Data.Rio) |
| `raio_m` | incerteza: ~11 m (ambos), ~14 m (câmera), ~28 m (acelerômetro) |
| `fontes` | `camera` / `acelerometro` / `ambos`. Acelerômetro só para subtipos de pavimento (buraco, tampão, obra de concessionária, rua sem asfalto, ponte) |
| `passagens_total`, `passagens_com_sinal`, `veiculos_distintos`, `linhas_distintas` | contagens simuladas (com_sinal ≤ total; veículos ≤ total; linhas ≤ veículos) |
| `confianca_visao` | 0–1 (vazio se só acelerômetro) |
| `intensidade_sinal` | pico vertical em g (vazio se só câmera) |
| `score` | 0–1: combinação simples de confiança, intensidade e fração de passagens com sinal (fórmula ilustrativa) |
| `motivo` | texto gerado a partir dos números acima |
| `evidencias` | JSON (jsonb): ids de capturas, eventos e `chamado_sintetico_relacionado` |
| `imagem_principal_url` | URL fictícia (vazio se só acelerômetro) |
| `primeira_vez_em`, `ultima_vez_em` | timestamps ISO com fuso -03:00 |
| `simulado`, `versao_pipeline` | `true`; `sim-1.0.0` / `sim-1.1.0` / `sim-1.2.0` por período |

Ficaram de fora (não observáveis da via por veículo ou envolvem pessoas): crimes, assistência social/pessoas em situação de rua, saúde, ônibus,
ruído, ambulantes, flanelinhas, pedidos/solicitações, escolas etc.

## Outros arquivos
- `*_catalogo_APROXIMADO.csv`: subtipos, bairros (centroides aproximados) e órgãos. Mapeamento subtipo→órgão e prazos são aproximações a validar.
- `legado/chamados_1746_SINTETICOS.csv.gz`: base anterior (250 mil chamados sintéticos, esquema de chamado do 1746). Origem dos pontos de `ocorrencias`.
- `../mapa/mapa_interativo_DADOS_SINTETICOS.html`: mapa feito sobre a base **legada** (ainda não regenerado a partir de `ocorrencias`).
