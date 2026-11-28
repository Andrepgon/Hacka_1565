# backend/app/pos_dado/ — julgamento, chamado no 1746 SIMULADO e verificação pelos ônibus

Segunda frente do produto: lê as linhas de `ocorrencias` gravadas pelo pré-dado, julga cada uma com o
agente de julgamento (LLM + ferramentas + travas no código), abre chamados no 1746 SIMULADO, manda as
de evidência intermediária ao operador e fecha ou reabre o chamado pelo que os ônibus veem depois do
reparo. Nas linhas do pré-dado escreve só `chamado_id`, `protocolo_1746` e `status = em_verificacao`.

| Arquivo | O que faz |
|---|---|
| `agente.py` | `JulgadorPosDado`: com chave (e sem `LLM_FAKE`), laço de ferramentas do LLM (até 6 rodadas, 45 s, 5 ocorrências em paralelo) que termina em `decidir`; sem chave, ou se o modelo falha ou demora, decidem as regras `regras-v1`. `aplicar_travas` confere a proposta contra as faixas de score (alta: score >= 0,75 e 3 ou mais ônibus; média: >= 0,45, sempre ao operador; baixa: descartar) e as duplicatas. `abrir_chamado` cria o chamado SIMULADO. |
| `ferramentas.py` | Consultas do agente, nenhuma escreve: `buscar_evidencia`, `chamados_proximos` (30 m), `verificar_jurisdicao` (órgão, serviço e prazo por `app.protocolos`, vias concedidas) e `impacto_onibus` (viagens por dia no trecho, de `data/gtfs_impacto.json`). `ESQUEMAS` as expõe ao LLM. |
| `servico.py` | Ciclo do chamado: `rodar` (julga as pendentes), `decidir_operador`, `dar_baixa` (reparo bom ou malfeito no mundo SIMULADO), `sincronizar_verificacao` (fecha ou reabre pelo que os ônibus viram) e `reaplicar_reparos` no boot. |
| `store.py` | `MemoryPosDadoStore` (testes, sem `DATABASE_URL`, salas) e `PostgresPosDadoStore`, que grava tudo como JSON em `pos_dado_chamados` e `pos_dado_decisoes` depois de cada operação. |
| `models.py` | `Chamado` (com prazo, impacto e linha do tempo), `Decisao` (trilha de auditoria de cada julgamento) e `Marco`. |
| `static/operador.html` | Tela do operador, servida em `/chamados` e `/operador`: fila, confirmar ou rejeitar, chamados, baixa. |
| `__init__.py` | Marca o pacote e resume a frente. |

Quem usa: `api/pos_dado.py` (`/api/pos-dado/*`), chamado por `operador.html`, `static/hoje.html` e
`V1_Site/site/chamados/index.html`; `rotas/` lê os chamados abertos e reabertos.

Teste: `uv run pytest -q tests/test_pos_dado.py` (travas, regras, laço roteirizado, ciclo pela API).
Limite conhecido: a duplicata compara o nome oficial do serviço com o nome do subtipo do catálogo, e os
dois só coincidem em buraco e lixo na via (docstring de `chamados_proximos`). Estado, decisões e limites:
`Olho na Pista/Pós-dado/Estado do código do pós-dado.md`. Exemplo real de decisões em produção:
`docs/evidencias/decisoes-agente-producao.json`.
