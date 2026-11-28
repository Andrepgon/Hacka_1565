# backend/app/pre_dado/agente/ — agente de percepção

Último passo do pré-dado: transforma as viagens de um dia em linhas da tabela `ocorrencias`, que o
pós-dado vai julgar. "Agente" aqui é uma política escrita em código, sem LLM próprio; a única chamada a
modelo possível é a do detector de visão, atrás da interface dele (`visao/`).

| Arquivo | O que faz |
|---|---|
| `percepcao.py` | `AgentePercepcao`: detecta o sinal, escolhe os quadros para a visão (varredura, quadros em volta de cada evento, confirmação por outros ônibus), descarta lombadas, agrupa por subtipo e raio do catálogo, filtra ruído, calcula o score (`calcular_score`) e grava a linha com o motivo de cada passo (`Decisao`). Também marca como `sumiu` a ocorrência em verificação que ficou sem sinal depois do reparo. `ResumoDia` é o que a API devolve. |
| `enderecos.py` | Geocodificador reverso com cache: logradouro e bairro pela camada oficial da Prefeitura (ArcGIS CadLog/Trechos_Logradouros, consultada pela rede). Qualquer falha devolve `None` e a linha fica sem endereço. |
| `__init__.py` | Marcador vazio do pacote. |

Score (fórmula do contrato): 0,35 x fração de passagens com sinal + 0,25 x min(ônibus / 5, 1) +
0,15 x min(linhas / 3, 1) + 0,25 x confiança da visão. Os cortes que usam o score ficam no pós-dado
(`pos_dado/agente.py`).

Quem usa: `pipeline.rodar_dia`, chamado por `POST /api/pre-dado/dias` e `POST /api/pos-dado/dia`;
`enderecos.py` entra quando o corpo pede `enderecos=true` (o padrão). Também `cli.py` (sem endereços) e
`V1_Site/site/nascimento/gerar_replay.py`, que confere o score recalculado contra o do backend.

Teste: `uv run pytest -q tests/test_pre_dado.py` (agente contra o gabarito, persistente e sumiu, fórmula
do score). Nos testes, a rede é bloqueada e o geocodificador cai no `None`. Contrato e estados da linha:
`Olho na Pista/Arquitetura/Tabela ocorrencias (contrato pré → pós).md`.
