# backend/app/pre_dado/sinal/ — detector de sinal (sem LLM)

Primeiro filtro do pré-dado: compara cada passagem de ônibus com o "normal do trecho" e marca como
evento de sinal (`EventoSinal`, tabela `eventos_sinal`) o que foge dele. Os eventos chamam a câmera
(`visao/`) e entram como evidência na linha de `ocorrencias` montada pelo agente (`agente/`).

| Arquivo | O que faz |
|---|---|
| `detector.py` | `aprender_normal`: o normal por célula de 20 m (mediana da velocidade, p95 dos picos, taxa de parada nos semáforos). `detectar_eventos`: impacto vertical, desvio lateral e lentidão anômala. `detectar_semaforos`: semáforo onde quase ninguém parou (apagado). `Limiares` guarda os valores em uso. |
| `__init__.py` | Marcador vazio do subpacote. |

Duas regras do contrato estão nos limiares: abaixo de 15 km/h um pico vertical é frenagem ou lombada,
não buraco (por isso a linha guarda `velocidade_media_kmh`), e picos a até 15 m de uma lombada conhecida
não viram evento. As posições dos semáforos vêm do mundo SIMULADO (`sim/`).

Quem usa: `agente/percepcao.py`, `pipeline.py` (`aprender_normal`) e `api/pre_dado.py` (eventos de uma
viagem em `GET /api/pre-dado/viagem`). Os limiares também aparecem no replay da tela Na rua
(`V1_Site/site/nascimento/gerar_replay.py`).

Teste: `uv run pytest -q tests/test_pre_dado.py` (buraco, lombada, semáforo apagado). Por que cada sinal:
`Olho na Pista/Pré-dado/00 - Nascimento do dado.md` e `Olho na Pista/Pré-dado/Tabelas de evidência
(capturas e eventos_sinal).md`.
