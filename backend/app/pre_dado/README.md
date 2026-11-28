# backend/app/pre_dado/ — do sensor do ônibus à linha em `ocorrencias`

Primeira frente do produto: a frota de ônibus SIMULADA passa pela rua, os detectores (sem LLM) marcam o
que foge do normal, o agente de percepção agrupa e dá nota, e cada problema vira uma linha na tabela
`ocorrencias`, que o pós-dado lê. Nas linhas, o pós-dado escreve só `chamado_id`, `protocolo_1746` e
`status = em_verificacao`.

| Arquivo | O que faz |
|---|---|
| [`sim/`](sim/README.md) | Mundo SIMULADO (gabarito, semáforos, lombadas, banco de imagens) e as viagens dos ônibus. |
| [`sinal/`](sinal/README.md) | Detector de sinal: aprende o normal do trecho e marca impacto, desvio, lentidão e semáforo apagado. |
| [`visao/`](visao/README.md) | Detector de visão: classifica o quadro da câmera numa lista fechada de rótulos. |
| [`agente/`](agente/README.md) | Agente de percepção (só código) e o geocodificador do endereço. |
| [`db/`](db/README.md) | Onde as linhas e as evidências são gravadas: memória ou Postgres + PostGIS. |
| `catalogo.py` | Lista fechada dos 16 rótulos, ligada a `data/subtipos_catalogo.csv`; raio de agrupamento e que evento de sinal serve de evidência para cada rótulo. |
| `geo.py` | Distância haversine e a classe `Rota` (ponto a N metros, projeção no trajeto). Também usado pelo pós-dado e por `rotas/`. |
| `models.py` | Formatos Pydantic: `Amostra`, `Quadro`, `Viagem`, `EventoSinal`, `Captura`, `Deteccao`, `Ocorrencia` e `Decisao`. |
| `pipeline.py` | Um dia SIMULADO de ponta a ponta: normal do trecho (20 viagens), frota do dia, agente e `Placar` contra o gabarito. |
| `revisao.py` | Conferência humana da tela Na rua; `sem_problema` descarta a linha, a não ser que ela já tenha virado chamado. |
| `cli.py` | Roda N dias no terminal, com store em memória e visão simulada. |
| `__init__.py` | Marca o pacote e resume o caminho. |

Quem usa: `api/pre_dado.py` (`POST /api/pre-dado/dias` chama `pipeline.rodar_dia`), `api/pos_dado.py`
(`POST /api/pos-dado/dia`) e `V1_Site/site/nascimento/gerar_replay.py` (gera o replay da tela Na rua).

```bash
uv run python -m app.pre_dado.cli --dias 3
uv run pytest -q tests/test_pre_dado.py tests/test_revisao_na_rua.py
```

O `orgao_sugerido` da linha vem da coluna `orgao` de `subtipos_catalogo.csv`, não de `app.protocolos`; o
órgão do chamado é decidido no pós-dado. Contrato da linha: `Olho na Pista/Arquitetura/Tabela ocorrencias
(contrato pré → pós).md`. Evidências: `Olho na Pista/Pré-dado/Tabelas de evidência (capturas e
eventos_sinal).md`. Estado: `Olho na Pista/Pré-dado/Estado do código do pré-dado.md`.
