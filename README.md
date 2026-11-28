# Olho na Pista

> Builders Day Rio · 28/11/2026. **README em construção**: os campos marcados com _(a preencher)_ ainda faltam.

- **Nome do time:** Gente Boa
- **Integrantes:** André Gonçalves, Daniel Barbosa, Gabriel Ladeira e João Lavall
- **Trilha:** Aberta (mobilidade urbana para a Prefeitura do Rio)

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
- **Pós-dado** (`backend/app/pos_dado/`): um **agente de julgamento** lê cada ocorrência nova e consulta
  ferramentas (evidência da câmera e do acelerômetro, chamado aberto a até 30 m, órgão e prazo do serviço,
  **viagens de ônibus por dia útil no trecho pelo GTFS real da SMTR**) antes de decidir: **abrir chamado** no
  1746 (SIMULADO), **anexar** a um chamado existente, **mandar para o operador** ou **descartar**. Com chave, quem
  decide é o LLM, num laço de ferramentas com teto de rodadas que termina em `decidir`. Sem chave
  (`LLM_FAKE=1`), as regras `regras-v1` fazem o mesmo e se identificam em cada decisão. O código confere toda
  proposta (**travas**): score ≥ 0,75 com ≥ 3 ônibus pode abrir sozinho; entre 0,45 e 0,75 vai sempre para o
  operador; duplicata a 30 m sempre anexa. O que a trava mudou fica registrado.
  **Ciclo fechado:** depois da baixa da equipe, a ocorrência entra em verificação. Se 5 passagens de ônibus
  seguidas não sentem nada, o chamado **fecha sozinho**. Se o sinal volta, o chamado **reabre com a evidência**
  (reparo que não resolveu). Código e decisões: `Olho na Pista/Pós-dado/Estado do código do pós-dado.md`.
- **Decisão humana:** o operador da Conservação confirma ou rejeita tudo o que tem evidência intermediária
  (`/api/pos-dado/fila`) e a equipe informa o reparo. Cada decisão guarda quem decidiu (agente, modelo ou
  operador), as ferramentas usadas, as travas acionadas e o motivo (`/api/pos-dado/decisoes`).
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

Tudo em `backend/app/pre_dado/`, `backend/app/pos_dado/`, `backend/app/api/pre_dado.py`,
`backend/app/api/pos_dado.py`, `backend/tests/test_pre_dado.py`, `backend/tests/test_pos_dado.py`,
`backend/scripts/`, `backend/data/` e o cofre `Olho na Pista/` foi escrito no dia. Os dias úteis do prazo não
descontam feriados.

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

**O ciclo completo do pós-dado, pela API** (cerca de 1 minuto):

```bash
URL=https://app-production-58520846.up.railway.app
curl -X POST $URL/api/pos-dado/reiniciar                                        # começa do zero
curl -X POST $URL/api/pos-dado/dia -H "Content-Type: application/json" -d '{}'  # 1 dia de ônibus + agente
curl $URL/api/pos-dado/fila                                                     # o que espera o operador
curl -X POST $URL/api/pos-dado/decisoes/DEC-0001/confirmar -H "Content-Type: application/json" -d '{"quem":"jurado"}'
curl $URL/api/pos-dado/chamados                                                 # chamados do 1746 SIMULADO
curl -X POST $URL/api/pos-dado/chamados/CH-0001/baixa -H "Content-Type: application/json" -d '{"qualidade":"bom"}'
curl -X POST $URL/api/pos-dado/chamados/CH-0002/baixa -H "Content-Type: application/json" -d '{"qualidade":"malfeito"}'
curl -X POST $URL/api/pos-dado/dia -H "Content-Type: application/json" -d '{}'  # os ônibus verificam
curl $URL/api/pos-dado/chamados/CH-0002                                         # linha do tempo: reaberto
curl $URL/api/pos-dado/painel                                                   # % no prazo x meta de 90%
```

Onde conferir: no segundo `dia`, `chamados_fechados` traz o chamado do reparo bem feito e `chamados_reabertos`
traz o do malfeito. Os ids da fila e dos chamados vêm das respostas anteriores. Se `DEC-0001` não estiver na
fila, use o id que `/fila` mostrar.

Deploy: o serviço usa `deploy/Dockerfile` (variável `RAILWAY_DOCKERFILE_PATH` no Railway). Para atualizar: `railway up --detach`.

## Rodar local

```bash
cd backend && uv sync && uv run pytest -q
uv run python -m app.pre_dado.cli --dias 3
LLM_FAKE=1 uv run uvicorn app.main:app --port 8000
```
