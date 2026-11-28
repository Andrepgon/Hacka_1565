# Olho na Pista

> Builders Day Rio · 28/11/2026. **README em construção**: os campos marcados com _(a preencher)_ ainda faltam.

- **Nome do time:** _(a preencher)_
- **Integrantes:** _(a preencher)_
- **Trilha:** _(a preencher)_

## Problema

_(a preencher: quem tem a dor, como resolve hoje e quanto custa. Rascunho em `Olho na Pista/01 - Problema e usuário.md`.)_

## Resumo

A frota de ônibus vira o sensor da cidade. Câmera frontal e acelerômetro percebem buraco, tampão solto,
alagamento, lixo, árvore caída, fio caído e semáforo apagado. Um **agente de percepção** junta os sinais por lugar
e por tipo e grava uma linha por problema. Um **agente de julgamento** (LLM) lê essas linhas, pede a evidência
quando precisa e decide o que vai para a Prefeitura.

## Arquitetura / abordagem

- **Pré-dado** (`backend/app/pre_dado/`): simulador → detector de sinal → detector de visão → agente de
  percepção → tabela `ocorrencias`. Esquemática: `Olho na Pista/Pré-dado/00 - Nascimento do dado.md`.
- **Pós-dado:** _(a preencher)_
- **Decisão humana:** _(a preencher)_
- **Como a IA foi usada para construir:** Claude Code, com a base de receitas do time.

### O que é simulado

Não há câmera nem acelerômetro de verdade em ônibus nesta demo. O **mundo** (onde estão os problemas), a série do
acelerômetro e os quadros da câmera são **simulados** sobre o trajeto real da linha 867 (GTFS da SMTR), e toda
linha gravada leva `simulado = true`. O que roda de verdade a cada execução: detector de sinal, detector de
visão, agente de percepção, busca do endereço na camada oficial de ruas da Prefeitura e a escrita no banco.
Mudar o gabarito (`PUT /api/pre-dado/mundo`) muda o resultado.

## O que veio pronto

- Templates de backend (FastAPI + LangGraph), front (React + Vite) e deploy (Docker + Railway) e as skills em
  `.claude/skills/`, de uma base de conhecimento do time preparada antes do evento (`docs/CONTRATO.md`).
- Bibliotecas de código aberto listadas em `backend/pyproject.toml` e `front/package.json`.
- Dados públicos: GTFS da SMTR (trajeto da linha 867), camada de logradouros da Prefeitura do Rio.
- `dados_SINTETICOS/` e `mapa/`: dados **sintéticos** gerados no dia por script (não são dados reais do 1746).

Tudo em `backend/app/pre_dado/`, `backend/app/api/pre_dado.py`, `backend/tests/test_pre_dado.py`,
`backend/data/` e o cofre `Olho na Pista/` foi escrito no dia.

## Deploy

**https://app-production-58520846.up.railway.app** (Railway, modo demonstração: LLM falso, visão simulada e dados em memória).

_(a preencher: exemplo para o jurado testar pela tela.)_ Enquanto a tela não está pronta, pela API:

```bash
URL=https://app-production-58520846.up.railway.app
curl $URL/health
curl -X POST $URL/api/pre-dado/dias -H "Content-Type: application/json" -d '{}'   # simula um dia de frota
curl "$URL/api/pre-dado/ocorrencias?score_min=0.7"                                # linhas geradas
curl $URL/api/pre-dado/mundo                                                      # gabarito SIMULADO
```

Deploy: o serviço usa `deploy/Dockerfile` (variável `RAILWAY_DOCKERFILE_PATH` no Railway). Para atualizar: `railway up --detach`.

## Rodar local

```bash
cd backend && uv sync && uv run pytest -q
uv run python -m app.pre_dado.cli --dias 3
LLM_FAKE=1 uv run uvicorn app.main:app --port 8000
```
