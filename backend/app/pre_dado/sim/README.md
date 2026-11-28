# backend/app/pre_dado/sim/ — o mundo e a frota SIMULADOS

Tudo aqui é SIMULADO. É o começo do fluxo: no lugar dos ônibus de verdade, o simulador gera o que um
equipamento de bordo mandaria (posição com erro de GPS, velocidade, picos do acelerômetro e quadros da
câmera) sobre a rua real da linha 867, a partir de um gabarito com os problemas escondidos. O resto do
pré-dado (detectores e agente) recebe só essas viagens.

| Arquivo | O que faz |
|---|---|
| `mundo.py` | Carrega o gabarito (`data/sim/mundo_padrao.json`: problemas, semáforos e lombadas) e o banco de imagens (`data/imagens/manifesto.json`). Diz como cada rótulo aparece nos sensores (pancada vertical, zona lenta, obstáculo). |
| `viagem.py` | `simular_viagem`: uma amostra por segundo e um quadro de câmera a cada 20 m, determinístico pela seed. `simular_dia`: várias viagens e ônibus num dia de serviço. |
| `__init__.py` | Marcador vazio do subpacote. |

Regra 3 do `AGENTS.md`: o gabarito só é lido pelo simulador e pelo placar (`pipeline.Placar`), nunca pelo
código de percepção. O banco de imagens no repositório tem só o manifesto (27 entradas, todas "gerada por
IA"); sem os arquivos, a visão roda no modo simulado (`visao/`).

Quem usa: `pipeline.py`, `api/pre_dado.py` (`GET/PUT /api/pre-dado/mundo`, `GET /api/pre-dado/viagem`,
`GET /api/pre-dado/imagens/{arquivo}`), `api/pos_dado.py` (reinício), `pos_dado/servico.py` (a baixa da
equipe conserta ou não o problema no mundo SIMULADO) e `cli.py`.

Teste: `uv run pytest -q tests/test_pre_dado.py`. Como funciona o simulador e o que é real:
`Olho na Pista/Dados/O que é real e o que é simulado.md`.
