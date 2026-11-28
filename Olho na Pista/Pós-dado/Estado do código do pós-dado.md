---
tags: [olho-na-pista, pos-dado, codigo]
atualizado: 2026-11-28 14h (horário do Rio)
dono: João Lavall (com Claude)
---

# Estado do código do pós-dado

Voltar para [[00 - Início]]. Registro completo das mudanças em [[Registro do João (pós-dado, pesquisa e repo)]].

## O que é

O pós-dado lê as linhas que o pré-dado grava em `ocorrencias` e faz o trabalho do despachador da Gerência de
Conservação: decide o que vira chamado, chama uma pessoa quando há dúvida e confere com os próximos ônibus se o
reparo durou. **Os chamados do 1746 são SIMULADOS** (protocolo `SIM-1746-…`): nada é enviado à Prefeitura.

## Arquivos

| Arquivo | O que faz |
|---|---|
| `backend/app/pos_dado/agente.py` | `JulgadorPosDado`: laço de ferramentas do LLM, regras `regras-v1` (sem chave), `aplicar_travas`, `faixa_do_score`, `abrir_chamado`. Julga até 5 ocorrências em paralelo (`PARALELO`), 45 s por ocorrência (`TEMPO_MAX_LLM_S`), no máximo 6 rodadas (`MAX_RODADAS`) |
| `backend/app/pos_dado/ferramentas.py` | As 4 ferramentas + esquemas para o LLM: `buscar_evidencia`, `chamados_proximos` (30 m), `verificar_jurisdicao` (órgão, prazo, via concedida), `impacto_onibus` (viagens/dia útil pelo GTFS). Prazos oficiais: buraco 6 dias úteis, obra de concessionária 15, semáforo 3; o resto vem do catálogo (aproximado) |
| `backend/app/pos_dado/servico.py` | `rodar` (verificação + julgamento + abertura), `decidir_operador`, `dar_baixa` (bom/malfeito), `sincronizar_verificacao` (fecha ou reabre), `reaplicar_reparos` (no boot) |
| `backend/app/pos_dado/store.py` | `MemoryPosDadoStore` (testes) e `PostgresPosDadoStore` (tabelas `pos_dado_chamados` e `pos_dado_decisoes`, documentos JSON; cópia em memória gravada a cada operação) |
| `backend/app/pos_dado/models.py` | `Chamado`, `Decisao`, `Marco` (linha do tempo) |
| `backend/app/pos_dado/static/operador.html` | Tela da **Central do operador** (HTML simples, sem build) |
| `backend/app/api/pos_dado.py` | Rotas `/api/pos-dado/*` |
| `backend/scripts/gtfs_impacto.py` → `backend/data/gtfs_impacto.json` | Viagens de dia útil e linhas a cada 50 m da rota 867, de todo shape do GTFS da SMTR a até 25 m |
| `backend/tests/test_pos_dado.py` | 12 testes (travas, regras, laço do LLM roteirizado, dado de fora cercado, ciclo completo pela API, GTFS, tela, raiz, órfão, Postgres opcional com `POSTGRES_TEST_URL`) |
| `docs/evidencias/decisoes-agente-producao.json` | Saída real do agente no Railway (10 decisões do `gpt-5.5`) |

## Decisões do João (dono da frente)

| Pergunta | Decisão |
|---|---|
| Quem decide | **LLM com ferramentas + travas no código.** Sem chave (`LLM_FAKE=1`), `regras-v1` faz o mesmo e se identifica em cada decisão. Modelo falhou ou demorou: regras decidem e a decisão registra o motivo |
| Limiares | Score ≥ 0,75 **e** ≥ 3 ônibus → o agente abre sozinho. 0,45 a 0,75 → **sempre** fila do operador. < 0,45 → descarta (volta a ser julgada se o score subir 0,15). Duplicata a 30 m → sempre anexa |
| Escrita no pré-dado | Só `chamado_id` e `protocolo_1746` (`vincular_chamado`) e `status = em_verificacao` na baixa. O pré-dado decide `sumiu` (5 passagens sem sinal) ou `persistente` (sinal voltou) |
| Reparo na demo | Botão com 2 opções: **bom** (tira o problema do gabarito simulado) ou **malfeito** (deixa). A qualidade fica no chamado e é reaplicada no boot |
| Prioridade | Ordem dos chamados: reabertos → prazo mais curto → mais viagens de ônibus/dia no trecho |

## Fluxo

```
ocorrência nova/persistente → agente: ferramentas → decidir
   → travas (faixa do score, duplicata) → abre chamado (SIM-1746) | fila do operador | anexa | descarta
operador confirma/rejeita → chamado aberto
equipe dá baixa (bom|malfeito) → ocorrência em_verificacao
próximo dia: pré-dado conta passagens → sumiu (fecha o chamado) | sinal volta (reabre com evidência)
```

## API

| Rota | Para quê |
|---|---|
| `POST /api/pos-dado/dia` | Um dia de ônibus (pré-dado) + pós-dado. É o botão "Rodar um dia" |
| `POST /api/pos-dado/rodar` | Só o pós-dado (verificação + julgamento) |
| `GET /api/pos-dado/fila` | Decisões pendentes do operador, com ocorrência e viagens/dia |
| `POST /api/pos-dado/decisoes/{id}/confirmar` · `/rejeitar` | Corpo `{"quem","nota"}`. Confirmar abre o chamado. Repetir dá 409 |
| `GET /api/pos-dado/decisoes?ocorrencia=` | Trilha de auditoria |
| `GET /api/pos-dado/chamados` · `/chamados/{id}` | Chamados ordenados e um chamado com a linha do tempo |
| `POST /api/pos-dado/chamados/{id}/baixa` | Corpo `{"qualidade":"bom"\|"malfeito","quem"}` |
| `GET /api/pos-dado/painel` | Chamados por status, % no prazo × meta de 90%, fila, decisões por ação, reaberturas |
| `POST /api/pos-dado/reiniciar` | Zera pré-dado + pós-dado e recarrega o gabarito |
| `GET /operador` | A tela. `GET /` redireciona para ela |

## Verificado

- **Local:** 114 testes passando; ciclo completo contra Postgres 16 + PostGIS 3.4, inclusive com reinício do
  servidor no meio (o reparo bom fecha, o malfeito reabre).
- **Produção (Railway, 28/11 ~13h30):** o agente decidiu com `gpt-5.5`, chamou as 4 ferramentas antes de decidir
  e seguiu as faixas sem precisar de trava: 7 chamados abertos sozinho, 2 para o operador, 1 descartado.
  Saída em `docs/evidencias/decisoes-agente-producao.json`.
- **Problema achado em produção e corrigido:** em sequência, 10 ocorrências levavam ~60 s e o `POST /dia` dava 502
  no Railway. Agora julga em paralelo. **Falta confirmar o tempo novo em produção.**

## Limitações conhecidas (não esconder)

- Prazo e datas dos chamados usam o relógio real; os dias do pré-dado são simulados.
- Dias úteis sem feriados.
- O "impacto" de viagens/dia cobre só o corredor da linha 867 (recorte do GTFS).
- Sem autenticação: qualquer pessoa com o link age como operador (é uma demo).
- Planejador (agenda por equipe) e Roteirizador (rota do dia) **não foram implementados**.
