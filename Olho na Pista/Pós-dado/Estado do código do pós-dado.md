---
tags: [olho-na-pista, pos-dado, codigo]
atualizado: 2026-11-28
---

# Estado do código do pós-dado

Voltar para [[00 - Início]]. Código em `backend/app/pos_dado/` e `backend/app/api/pos_dado.py`. Testes: `backend/tests/test_pos_dado.py`.

## Decisões do João (dono da frente)
| Pergunta | Decisão |
|---|---|
| Quem decide | **LLM com ferramentas + travas no código.** Sem chave (`LLM_FAKE=1`), `regras-v1` faz o mesmo e se identifica em cada decisão |
| Limiares | Score ≥ 0,75 **e** ≥ 3 ônibus → abre sozinho. 0,45 a 0,75 → **sempre** fila do operador. < 0,45 → descarta (reavalia se o score subir 0,15) |
| Escrita no pré-dado | Só `chamado_id`, `protocolo_1746` (método `vincular_chamado`) e `status = em_verificacao` na baixa |
| Reparo na demo | Botão com 2 opções: **bom** (tira o problema do gabarito) ou **malfeito** (deixa) |

## Fluxo
```
ocorrência nova/persistente → agente: buscar_evidencia, chamados_proximos (30 m), verificar_jurisdicao, impacto_onibus → decidir
   → travas (faixa do score, duplicata) → abre chamado (SIM-1746) | fila do operador | anexa | descarta
operador confirma/rejeita → chamado aberto
equipe dá baixa (bom|malfeito) → ocorrência em_verificacao
próximo dia: pré-dado conta passagens → sumiu (fecha o chamado) | sinal volta (reabre com evidência)
```

## API para as telas (Daniel)
| Rota | Tela |
|---|---|
| `POST /api/pos-dado/dia` | Botão "Rodar um dia" (pré-dado + pós-dado) |
| `GET /api/pos-dado/fila` | **Fila do operador** (Confirmar / Descartar) |
| `POST /api/pos-dado/decisoes/{id}/confirmar` · `/rejeitar` | Botões da fila. Corpo `{"quem","nota"}` |
| `GET /api/pos-dado/chamados` · `/chamados/{id}` | Lista e **linha do tempo** do chamado |
| `POST /api/pos-dado/chamados/{id}/baixa` | Botões "Reparo bem feito" / "Reparo malfeito". Corpo `{"qualidade":"bom"\|"malfeito"}` |
| `GET /api/pos-dado/decisoes?ocorrencia=` | Trilha de auditoria (ferramentas usadas, travas, decisor) |
| `GET /api/pos-dado/painel` | Números: chamados por status, % no prazo × meta 90%, fila, reaberturas |
| `POST /api/pos-dado/reiniciar` | Zera pré + pós e restaura o gabarito |

## Falta
- [x] `impacto_onibus`: viagens/dia útil do trecho pelo **GTFS real da SMTR** (`backend/data/gtfs_impacto.json`, gerado por `backend/scripts/gtfs_impacto.py`). Vai no motivo, no texto do chamado e na ordem dos chamados (reabertos → prazo → viagens/dia)
- [x] Chamados e decisões em **Postgres** quando há `DATABASE_URL` (tabelas `pos_dado_chamados` e `pos_dado_decisoes`, JSON). Sobrevivem a redeploy; o reparo "bom" é reaplicado no gabarito no boot; vínculo órfão (`chamado_id` sem chamado) volta a ser julgado
- [ ] Feriados no cálculo de dias úteis
- [ ] Telas
