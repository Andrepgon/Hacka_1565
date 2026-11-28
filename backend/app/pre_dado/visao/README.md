# backend/app/pre_dado/visao/ — detector de visão

Diz o que um quadro da câmera frontal do ônibus mostra, escolhendo numa lista fechada (os 16 rótulos de
`catalogo.py`, mais `lombada` e `nada`). O agente de percepção (`agente/`) pede os quadros; cada resposta
vira uma `Captura` com `Deteccao` (tabela `capturas`) e conta como evidência na linha de `ocorrencias`.

| Arquivo | O que faz |
|---|---|
| `detector.py` | Interface `DetectorVisao` e duas implementações. `DetectorModelo` manda os pixels ao modelo multimodal por `app.llm.call_model` (papel `router`), valida a resposta contra a lista fechada e guarda em cache pelo hash da imagem. `DetectorSimulado` (`simulado-v1`) lê o rótulo declarado no banco de imagens e sorteia perdas e alarmes falsos, sem ver pixels. |
| `__init__.py` | Marcador vazio do subpacote. |

Em produção roda o `DetectorSimulado`: `api/pre_dado.py` só escolhe o `DetectorModelo` com `LLM_FAKE`
desligado, chave da OpenAI e todos os arquivos do banco no disco, e `data/imagens/` só tem o manifesto.
O `DetectorModelo` roda nos testes, com o modelo trocado por um roteiro. `lombada` não é problema: serve
para o agente aprender lombadas que a cidade ainda não lista. Nada sobre pessoas ou placas (regra 4).

Quem usa: `agente/percepcao.py` e `api/pre_dado.py`. Teste: `uv run pytest -q tests/test_pre_dado.py`
(visão validada e em cache). Câmeras dos ônibus reais: `Olho na Pista/Dados/Câmeras e sensores dos ônibus.md`.
