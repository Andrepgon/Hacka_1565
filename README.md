# Olho na Pista

> Builders Day Rio · 28/11/2026 · Trilha Aberta · Time Gente Boa

- **Nome do time:** Gente Boa
- **Integrantes:** André Gonçalves, Daniel Barbosa, Gabriel Ladeira e João Lavall
- **Trilha:** Aberta (mobilidade urbana para a Prefeitura do Rio)

**Em uma frase:** a frota de ônibus vira o sensor da cidade. Um agente transforma o que os ônibus sentem em
chamados para a Conservação, manda o duvidoso para uma pessoa e **usa os próximos ônibus para conferir se o
reparo durou**, reabrindo o chamado com evidência quando não durou.

**Testar agora:** o agente trabalha na tela **Chamados**: https://app-production-58520846.up.railway.app/chamados
→ **▶ Rodar um dia de ônibus**. O site com mapa e chat está em https://olho-na-pista.vercel.app/.

## Para quem avalia: onde está cada critério

| Critério | Evidência no repositório |
|---|---|
| **Impacto real** | Usuário: despachador das 23 Gerências de Conservação. Meta oficial de 90% de buracos no prazo, realizado 86,1%; 147 mil chamados/ano; 82,9% dos servidores aptos a se aposentar (seção Problema; fonte em `Olho na Pista/Pesquisa/Seconserva - Relatório de Gestão 2024.md`). Prioridade pelas **viagens de ônibus por dia útil no trecho** (GTFS real da SMTR). **Demanda já declarada pela Prefeitura:** o edital IplanRio 03/2025 pede detecção de buracos por câmera em veículos, com backoffice de validação manual; o contrato do Sistema RIO exige câmera frontal nos ônibus novos com imagens entregues por API em formato para visão computacional (`Olho na Pista/Pesquisa/Contexto do Rio.md`, `Olho na Pista/Dados/Câmeras e sensores dos ônibus.md`) |
| **Fluxo agêntico** | `backend/app/pos_dado/agente.py`: laço de ferramentas do LLM (`buscar_evidencia`, `chamados_proximos`, `verificar_jurisdicao`, `impacto_onibus`) que termina em `decidir`; travas no código (`aplicar_travas`); fila do operador; verificação do reparo pelos ônibus (`servico.py`). **Saída real em produção:** `docs/evidencias/decisoes-agente-producao.json` (10 decisões do `gpt-5.5`, com ferramentas e motivo) |
| **Produto** | Tela Chamados (`/chamados`): fila com Confirmar/Descartar, chamados com linha do tempo, baixa da equipe, painel com % no prazo × meta. Passo a passo em "Teste do jurado" |
| **Engenharia** | 114 testes sem rede e sem chave (`cd backend && uv run pytest -q`), incluindo o ciclo completo e o laço do LLM roteirizado; Postgres + PostGIS testado de verdade; fallback sem chave; ponto único de LLM (`app/llm.py`); contrato entre as frentes (`Olho na Pista/Arquitetura/Tabela ocorrencias (contrato pré → pós).md`) |
| **Ideia** | Usar a frota que **já roda** como sensor (custo marginal quase zero) e priorizar a malha que o transporte público usa. O diferencial não é o sensor (acelerômetro que detecta buraco já existe), é o **ciclo fechado**: detecção → chamado → prazo → **os próximos ônibus conferem se o reparo durou** → fecha ou reabre com evidência. O edital 03/2025 da Prefeitura detecta, mas não verifica o reparo nem prioriza por impacto no ônibus (`Olho na Pista/02 - Visão do produto.md`) |
| **Apresentação (honestidade)** | Ônibus, câmera, acelerômetro e 1746 são SIMULADOS, com selo na tela e `simulado = true` em toda linha. Reais: trajeto e viagens/dia (GTFS SMTR), ruas oficiais, o LLM decidindo, o banco. Pitch e roteiro: `docs/pitch.md`, `docs/roteiro-demo.md` |


## Problema

**Quem tem a dor:** o despachador local de cada uma das **23 Gerências de Conservação** da Secretaria Municipal
de Conservação (Seconserva). Ele recebe os chamados do 1746 e monta a programação diária das equipes de
tapa-buraco.

**Como resolve hoje:** espera o cidadão reclamar no 1746, prioriza a fila no olho e só sabe se o reparo durou
quando alguém reclama de novo ou quando um fiscal vai ao local.

**Quanto custa** (Relatório Anual de Gestão 2024 da Seconserva):
- **147.186 chamados** do 1746 em 2024 (+9,6% sobre 2023) e cerca de **140 mil buracos** fechados.
- Meta oficial de **90%** dos chamados de buraco atendidos no prazo: realizado **86,1%**.
- **82,9%** dos servidores da secretaria já podem se aposentar, sem concurso previsto.
- O **TCM-RJ** acompanha a qualidade do asfalto e tem determinações em aberto para a secretaria.

Fontes e detalhes: `Olho na Pista/Pesquisa/Seconserva - Relatório de Gestão 2024.md`.

## Resumo

A frota de ônibus vira o sensor da cidade. Câmera frontal e acelerômetro percebem buraco, tampão solto,
alagamento, lixo, árvore caída, fio caído e semáforo apagado. Um **agente de percepção** junta os sinais por lugar
e por tipo e grava uma linha por problema. Um **agente de julgamento** (LLM) lê essas linhas, pede a evidência
quando precisa e decide o que vai para a Prefeitura.

## Os agentes (onde ver e onde está o código)

```mermaid
flowchart LR
    O[Ônibus: GPS, acelerômetro, câmera<br/>SIMULADOS no trajeto real da 867] --> P[Agente de percepção<br/>pré-dado]
    P -->|uma linha por problema| T[(Tabela ocorrencias<br/>Postgres + PostGIS)]
    T --> J[Agente de julgamento<br/>pós-dado, LLM + ferramentas]
    J -->|evidência forte| C[Chamado no 1746<br/>SIMULADO]
    J -->|evidência intermediária| H{Operador da<br/>Conservação}
    H -->|confirma| C
    C --> E[Equipe dá baixa]
    E -->|próximos ônibus| P
    P -->|sem sinal: sumiu| F[Chamado fecha]
    P -->|sinal voltou| R[Chamado reabre com evidência]
```

| Agente | O que decide | Ferramentas e dados | Onde o código trava ou o humano entra | Código e testes | Onde ver |
|---|---|---|---|---|---|
| **Agente de percepção** (pré-dado) | Quais quadros da câmera olhar, o que é o mesmo problema (agrupamento por lugar e tipo), o que é ruído ou lombada conhecida, o score e quando um problema "sumiu" | Detector de sinal (sem LLM), detector de visão (`call_model` com lista fechada de rótulos), camada oficial de ruas da Prefeitura | Só grava subtipos da lista fechada; nada sobre pessoas ou placas; tudo com `simulado = true` | `backend/app/pre_dado/agente/percepcao.py` · `tests/test_pre_dado.py` | Site: aba do mapa; API `/api/pre-dado/ocorrencias` |
| **Agente de julgamento** (pós-dado) | Abrir chamado, anexar a um existente, mandar para o operador ou descartar, com o motivo | LLM num laço de ferramentas: `buscar_evidencia`, `chamados_proximos` (30 m), `verificar_jurisdicao` (órgão, prazo, via concedida), `impacto_onibus` (**viagens/dia pelo GTFS real da SMTR**), termina em `decidir` | **Travas no código:** score ≥ 0,75 com ≥ 3 ônibus pode abrir; 0,45 a 0,75 vai **sempre** para o operador; duplicata sempre anexa. Sem chave, `regras-v1` decide e se identifica | `backend/app/pos_dado/agente.py` (+ `ferramentas.py`, `servico.py`) · `tests/test_pos_dado.py` | tela **Chamados**: fila, chamados, linha do tempo e "O que o agente decidiu" |
| **Verificação pelos ônibus** (ciclo fechado) | Depois da baixa da equipe, se o reparo durou: fecha o chamado ou reabre com a evidência | Contagem de passagens sem sinal no pré-dado (5 seguidas) | A equipe informa o reparo; o sistema não confia, confere | `backend/app/pos_dado/servico.py` (`dar_baixa`, `sincronizar_verificacao`) | Tela Chamados: "Reaberto pelos ônibus" na linha do tempo |
| Chat do site (apoio) | Responde perguntas sobre os dados | OpenAI via função do Vercel | — | `V1_Site/site/api/chat.js` | Site: aba de chat |

Cada decisão do agente de julgamento fica gravada com quem decidiu (modelo, regras ou operador), as ferramentas
usadas na ordem, as travas que mudaram a proposta e o motivo (`/api/pos-dado/decisoes`).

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
- **Como a IA foi usada para construir:** Claude Code em sessões paralelas, uma por frente (pré-dado, pós-dado,
  site), com a base de receitas do time (`.claude/skills/`). Os commits feitos com IA levam `Co-Authored-By`. As
  decisões de produto (limiares, quem decide, o que é simulado) estão registradas no cofre `Olho na Pista/`.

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
- Site (`V1_Site/`): bibliotecas Leaflet, leaflet-heat e Chart.js (em `static/vendor/`); mapa base MapTiler.
- O GTFS da SMTR veio do repositório do desafio (`mobilidade/referencias/gtfs_schedule.zip`); as viagens/dia
  são calculadas por `backend/scripts/gtfs_impacto.py`, escrito no dia.

Tudo em `backend/app/pre_dado/`, `backend/app/pos_dado/`, `backend/app/api/pre_dado.py`,
`backend/app/api/pos_dado.py`, `backend/tests/test_pre_dado.py`, `backend/tests/test_pos_dado.py`,
`backend/scripts/`, `backend/data/` e o cofre `Olho na Pista/` foi escrito no dia. Os dias úteis do prazo não
descontam feriados.

## Deploy

- **Site (mapa e chat):** https://olho-na-pista.vercel.app/
  (abre na aba Boas-vindas, a primeira da barra lateral)
- **Boas-vindas (o produto em seis batidas, ilustração):** https://app-production-58520846.up.railway.app/boas-vindas
  (a raiz do Railway leva para ela; o botão final abre a tela Hoje)
- **Chamados (agente do pós-dado):** https://app-production-58520846.up.railway.app/chamados

Estado de produção: LLM real (`gpt-5.5`) decide no pós-dado e os dados ficam em Postgres. Ônibus, câmera,
acelerômetro e chamados do 1746 são **SIMULADOS** (selo na tela).

### Teste do jurado (pela tela, cerca de 3 minutos)

1. Abra **https://app-production-58520846.up.railway.app/chamados** (a tela Chamados, onde o agente de
   julgamento trabalha). O site https://olho-na-pista.vercel.app/ mostra o mapa e o chat.
   Se já houver chamados de outro teste, clique em **Reiniciar demo**.
2. Clique em **▶ Rodar um dia de ônibus**. Com o modelo, o agente leva de 20 a 40 segundos para julgar.
   **Confira:** a faixa azul diz quantas decisões o agente tomou e quantos chamados abriu, e a **Fila do operador**
   mostra as ocorrências de evidência intermediária, com o motivo escrito pelo agente, as ferramentas que ele usou
   e as viagens de ônibus por dia no trecho (GTFS real).
   → *Por que importa:* o buraco passa a existir para a Prefeitura sem ninguém ligar para o 1746, e a fila já vem
   priorizada por quantas viagens de ônibus passam ali.
3. Na fila, clique em **Confirmar e abrir chamado** em um item. **Confira:** o chamado aparece em "Chamados do
   1746" com protocolo `SIM-1746-…` e prazo.
   → *Por que importa:* o agente não abre sozinho o que é duvidoso. Uma pessoa decide, e a decisão fica registrada.
4. Em dois chamados de **buraco**, clique em **Equipe: reparo bem feito** num e **Equipe: reparo malfeito** no
   outro.
5. Clique de novo em **▶ Rodar um dia de ônibus**. **Confira:** a faixa diz "1 fechados e 1 reabertos pelos
   ônibus". Abra a **Linha do tempo** do chamado reaberto: "Reaberto pelos ônibus: o sinal voltou depois do
   reparo".
   → *Por que importa:* hoje ninguém confere de forma sistemática se o reparo durou, e o TCM cobra a qualidade do
   asfalto. Aqui os próprios ônibus conferem e geram evidência para a fiscalização.
6. Em **O que o agente decidiu**, cada decisão mostra quem decidiu (modelo ou operador), o motivo e as travas
   do código.
   → *Por que importa:* toda decisão é auditável: ferramentas usadas, motivo e o que a regra do código mudou.

Pela API (alternativa ao teste pela tela):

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

## Estrutura do repositório

| Pasta | O que tem |
|---|---|
| `backend/app/pre_dado/` | Pré-dado: simulador (`sim/`), detector de sinal (`sinal/`), detector de visão (`visao/`), agente de percepção (`agente/`), banco (`db/`, Postgres + PostGIS ou memória) |
| `backend/app/pos_dado/` | Pós-dado: agente de julgamento (`agente.py`), ferramentas (`ferramentas.py`), operações do chamado (`servico.py`), banco (`store.py`), tela do operador (`static/operador.html`) |
| `backend/app/api/` | Rotas HTTP: `pre_dado.py` (`/api/pre-dado/*`) e `pos_dado.py` (`/api/pos-dado/*`) |
| `backend/app/llm.py` | Ponto único de chamada ao modelo (`call_model`), com cascata, custo e modo falso para testes |
| `backend/tests/` | Testes sem rede e sem chave (`uv run pytest -q`) |
| `backend/scripts/` | `gtfs_impacto.py`: gera as viagens de ônibus por dia por trecho a partir do GTFS da SMTR |
| `backend/data/` | Gabarito do mundo simulado, rota da linha 867, catálogo de subtipos, viagens/dia (GTFS) |
| `V1_Site/site/` | Site do Vercel (mapa e chat) |
| `V1_Site.zip`, `V2_Site.zip` | Pacotes do site gerados no dia, a cada versão publicada (o código legível é `V1_Site/`; o histórico está nos commits) |
| `deploy/` | Dockerfile e configuração do Railway |
| `docs/` | Contrato dos templates, roteiro da demo e pitch |
| `Olho na Pista/` | Cofre do Obsidian: pesquisa, decisões, contratos entre as frentes e estado de cada parte |
| `dados_SINTETICOS/`, `mapa/` | Dados **sintéticos** gerados no dia e o mapa de demonstração |
| `front/` | Front React do template (não usado na demo) |

## Rodar local

```bash
cd backend && uv sync && uv run pytest -q
uv run python -m app.pre_dado.cli --dias 3
LLM_FAKE=1 uv run uvicorn app.main:app --port 8000
```
