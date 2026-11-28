---
tags: [olho-na-pista, hackathon, registro, handoff]
autor: João Lavall (com Claude)
atualizado: 2026-11-28 14h (horário do Rio)
---

# Registro do João: pós-dado, pesquisa e repositório

Voltar para [[00 - Início]]. Para outra pessoa (ou outro Claude) continuar sem reler a conversa. Estado técnico do
pós-dado em [[Estado do código do pós-dado]].

## Quem cuida de quê (para não pisar no trabalho do outro)

| Área | Dono | Observação |
|---|---|---|
| `backend/app/pre_dado/`, `backend/app/api/pre_dado.py`, `backend/data/sim/` | André | O João só acrescentou `vincular_chamado` no store e corrigiu datas no Postgres (ver abaixo) |
| `backend/app/pos_dado/`, `backend/app/api/pos_dado.py`, `backend/tests/test_pos_dado.py`, `backend/scripts/gtfs_impacto.py` | João | |
| `README.md`, `AGENTS.md`, `docs/roteiro-demo.md`, `docs/pitch.md`, `docs/evidencias/` | João | O README é o que a avaliação lê primeiro |
| `V1_Site/site/` (site do Vercel) | André e a sessão do Claude dele | **Fonte única é a pasta `V1_Site/site/`.** Os zips (`V1_Site.zip`, `V2_Site.zip`) são cópias e sobrescrevem mudanças ao regenerar. O ícone "Central do operador" que o João pôs (`2fc9658`) foi apagado por uma regeneração |
| `Olho na Pista/` (cofre) | todos | Notas de pesquisa e decisões |

## Deploys (como funcionam hoje)

- **Railway** (`https://app-production-58520846.up.railway.app`): backend + Central do operador (`/operador`; `/`
  redireciona para ela). Publica a partir da `main` sozinho. Tem `OPENAI_API_KEY` (LLM real, `gpt-5.5`) e
  `DATABASE_URL` (Postgres). A visão ainda roda `simulado-v1` porque as imagens do banco não estão no deploy.
- **Vercel** (`https://hacka1565-site.vercel.app/`): site com mapa e chat, publicado da pasta `V1_Site/site/`
  (`vercel.json`). Lê o pré-dado do Railway por rewrite `/api/ao-vivo/*`. **Não mostra o pós-dado.** Sem tela de
  login desde ~14h10.
- **Cada push na `main` vai para produção.** Rodar `cd backend && uv run pytest -q && uv run ruff check .` antes.

## Mudanças no código (commits do João, em ordem)

| Commit | O quê | Por quê |
|---|---|---|
| `cacde9b` | Postgres do pré-dado: sessão em UTC e datas devolvidas sem fuso | Com Postgres, o 2º dia simulado dava 500 (`can't compare offset-naive and offset-aware datetimes`) |
| `66e05e2` | Pós-dado: agente de julgamento, fila do operador, chamados, baixa e verificação | Os 20 pontos de Fluxo Agêntico moram aqui |
| `bfc97d4` | Viagens de ônibus por dia útil no trecho (GTFS real) | Prioridade pela malha do transporte; "este buraco afeta 965 viagens/dia" |
| `934907b` | Descompactou `V1_Site.zip` em pasta | O júri lê código, não zip |
| `f95d825` | Tela `/operador` | Lugar onde o humano confirma e vê o ciclo |
| `b0b5144` | Pós-dado no Postgres; reparo bom reaplicado no boot; vínculo órfão volta a ser julgado | Sem isso, um redeploy apagava os chamados e travava as ocorrências |
| `bdcd0ca` | Julgamento em paralelo (5 por vez, 45 s cada) | Em produção, 10 ocorrências em sequência levavam ~60 s e o `POST /dia` dava 502 |
| `9d326f5` | `/` do Railway redireciona para `/operador` | Antes a raiz mostrava o chat "Assistente" do template |
| `cccec04`, `502f51d` | README com mapa dos agentes, estrutura do repo, critério → evidência; `AGENTS.md`; `.gitattributes`; evidência de produção | O repo será lido por uma IA avaliadora |

## Pesquisa (notas no cofre)

- [[Seconserva - Relatório de Gestão 2024]]: meta de 90% de buracos no prazo × 86,1%; 147 mil chamados; 82,9% dos
  servidores aptos a se aposentar; TCM cobrando a qualidade do asfalto; despachadores locais nas 23 Gerências.
- [[Sistemas da Prefeitura (stack)]]: Python/Prefect/dbt/BigQuery, Keycloak (Identidade Carioca), barramento com
  JWT, MCP como padrão de IA, React; convenção de colunas do Data Lake.
- [[Órgãos por tema (vias, semáforos, quebra-molas, ônibus, rodovias)]]: quem cuida de quê; ~5,8 mil lombadas
  abertas (OSM) para filtrar falso positivo; Sistema Rio sendo licitado.
- [[Onde instalar o acelerômetro (OF 1721-59)]]: 3 sensores no chassi, filtros por eixo e lado, CAN/FMS.
- [[Decisão - 1746 ou Conservação direto]], [[Ideia descartada - Comlurb]], [[Tabela ocorrencias (contrato pré → pós)]].

## Pendências (em 28/11, 14h)

- [ ] Confirmar em produção que `POST /api/pos-dado/dia` cabe no tempo com o LLM (correção `bdcd0ca`).
- [ ] Clicar **Reiniciar demo** em `/operador` antes de enviar o formulário (há dados de teste lá).
- [x] Decidir o dono único do site e apagar `V1_Site.zip` e `V2_Site.zip` no fim (apagados em 28/11).
- [ ] Se quiserem o site levando ao agente: recolocar o ícone "Central do operador" na fonte do site.
- [ ] Frase de um mentor ou servidor da Prefeitura para `docs/pitch.md` (opcional).
- [ ] Formulário até **17h30**: repo `github.com/Andrepgon/hacka_1565` + deploy.

## Agentes: o que existe × o que foi só planejado

| Agente | Estado |
|---|---|
| Percepção (pré-dado) | **Implementado** (André) |
| Julgamento (pós-dado) + verificação pelos ônibus | **Implementado** (João) |
| Sentinela | Virou, na prática, a percepção + o julgamento (o desenho original está em [[Agente 1 - Sentinela]]) |
| Planejador (agenda por equipe) e Roteirizador (rota do dia) | **Não implementados**: só desenho no cofre. Não citar como pronto |
