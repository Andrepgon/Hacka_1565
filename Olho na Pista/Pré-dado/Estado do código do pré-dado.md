---
tags: [olho-na-pista, pre-dado, codigo]
atualizado: 2026-11-28 12:50
---

# Estado do código do pré-dado

Voltar para [[00 - Nascimento do dado]]. Código em `backend/app/pre_dado/` (commit `9e12274`).

## O que já funciona (102 testes passando, sem rede)

| Peça | Arquivo | O que faz |
|---|---|---|
| Simulador | `sim/mundo.py`, `sim/viagem.py` | Mundo com gabarito (`backend/data/sim/mundo_padrao.json`) e viagens no trajeto real da linha 867: velocidade, picos do acelerômetro por segundo e um quadro a cada 20 m |
| Detector de sinal | `sinal/detector.py` | Aprende o normal do trecho e acha impacto vertical, desvio lateral, lentidão anômala e semáforo onde ninguém parou. Sem LLM |
| Detector de visão | `visao/detector.py` | Por modelo (via `call_model`, lista fechada de rótulos, cache por conteúdo) ou simulado (sem chave) |
| Agente de percepção | `agente/percepcao.py` | Decide quais quadros olhar, agrupa por lugar e subtipo, descarta ruído e lombadas, calcula o score do contrato e grava a linha com o motivo |
| Banco | `db/store.py`, `db/postgres.py`, `db/schema.sql` | Memória (padrão) ou Postgres + PostGIS com as tabelas do contrato |
| API | `app/api/pre_dado.py` | `/api/pre-dado/*` |
| Terminal | `cli.py` | `uv run python -m app.pre_dado.cli --dias 3` |

Resultado de um dia simulado (12 viagens, 6 km): **9 de 9 problemas do gabarito encontrados**, com 0 ou 1 alarme falso de score baixo (abaixo de 0,45). As lombadas não viram ocorrência. No segundo dia, as mesmas ocorrências mantêm o id e passam a `persistente`.

## API para o pós-dado e para a tela

| Rota | Para quê |
|---|---|
| `POST /api/pre-dado/dias` | Simula um dia e grava as ocorrências. Devolve resumo, log de decisões e placar |
| `GET /api/pre-dado/ocorrencias?status=&score_min=` | As linhas |
| `GET /api/pre-dado/ocorrencias/{id}` | Uma linha e o histórico por dia |
| `GET /api/pre-dado/capturas/{id}` | Evidência: quadro e o que foi detectado |
| `GET /api/pre-dado/eventos/{id}` | Evidência: evento de sinal e o trecho da série |
| `GET /api/pre-dado/viagem?seed=` | Uma viagem com série, quadros e eventos (tela "Uma viagem") |
| `GET` / `PUT /api/pre-dado/mundo` | Ver ou trocar o gabarito |
| `POST /api/pre-dado/reiniciar` | Apaga só o que este pipeline simulou |

## Decisões tomadas no código (rodada 2, pela recomendação)

- **Q8:** o subtipo vem do catálogo do time (`backend/data/subtipos_catalogo.csv`), só 16 rótulos visíveis da rua.
- **Q9:** termos Passagem, Captura, Evento de sinal, Detecção e Ocorrência, como no código.
- **Q10 (mudou):** em vez de CLIP + RF-DETR, a visão usa o modelo multimodal da cascata, pelo ponto único de LLM (`call_model`). Motivo: sem dependência pesada no deploy. Sem chave, roda o detector simulado, que se identifica como `simulado-v1` em cada detecção.
- **Q12:** semáforo pelo padrão de velocidade, com posições do mundo simulado (falta trocar por OpenStreetMap).
- **Q13:** id estável, `ocorrencias_historico`, estados do contrato. `sumiu` só depois de `em_verificacao` e 5 passagens sem sinal.
- **Colunas:** a `ocorrencias` segue o SQL do contrato como está hoje. Se renomearem, muda em `models.py`, `db/postgres.py` e `db/schema.sql`.
- **Endereço:** a rua e o bairro vêm da camada oficial de logradouros da Prefeitura, ao vivo.

## O que falta

- [ ] **Imagens do banco** (`backend/data/imagens/`): só existe o manifesto. Sem os arquivos, o detector por modelo não roda.
- [ ] **Chave da OpenAI** no ambiente: hoje não há, então a visão roda simulada.
- [ ] **`DATABASE_URL`** do Supabase: sem ela, as linhas ficam em memória. O store de Postgres está escrito, mas ainda não foi testado contra um banco de verdade.
- [ ] **Deploy:** não há projeto no Railway da conta logada.
- [ ] Telas "Uma viagem" e "Fim do dia" ([[V0 da apresentação do pré-dado]]).
- [ ] Tipo de evento `semaforo_parada_longa` (existe no contrato, ainda não é detectado).
