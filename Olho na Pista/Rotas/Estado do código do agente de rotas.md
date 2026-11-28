# Estado do código do agente de rotas (28/11)

Contrato: `docs/contrato-rotas.md` e `docs/contrato-rotas.exemplo.json`. O backend devolve exatamente esse Plano.

## Arquivos
- `backend/app/rotas/agente.py`: regras, travas (`conferir_rota`), laço do LLM, plano em memória (`EstadoRotas`).
- `backend/app/api/rotas.py`: rotas da API. Registradas em `backend/app/main.py` (`app.state.rotas`).
- `GET /rotas` serve `backend/app/rotas/static/rotas.html` (a página é de outra pessoa); sem o arquivo, 404 claro.
- `backend/tests/test_rotas.py`: testes sem rede e sem chave.

## API
`POST /api/rotas/propor` (`{"max_paradas_por_equipe": 4}`), `GET /api/rotas`, `POST /api/rotas/{orgao}/aprovar`
(`{"quem"}`), `POST /api/rotas/{orgao}/refazer` (`{"motivo"}`). Órgão sem rota no plano → 404.

## Regras (código)
- Entram os chamados do pós-dado com status `aberto` ou `reaberto`.
- Órgão = `app.protocolos.protocolo(subtipo_id da ocorrência)`; sem ocorrência, `chamado.orgao`.
- Fora das rotas (`fora_da_prefeitura`): COR, vias concedidas (Linha Amarela, Dutra, Transolímpica; orgao
  LAMSA/RIOSP/VIARIO) e qualquer órgão fora das equipes da Prefeitura (Light etc.).
- Prioridade: prazo estourado (`prazo_em < hoje`) ou reaberto → prazo mais cedo → mais `viagens_dia_util`.
- Máximo de paradas por equipe; o excedente vai para `adiadas` com motivo.
- km = haversine × 1,3, base → paradas → base, 1 casa. Cor fixa por órgão.

## Agente (LLM)
Por equipe, em paralelo (`asyncio.gather`), teto de 40 s cada. Ferramentas: `distancias` e `propor_rota(ordem,
motivos)`. Dados e o pedido do gestor (refazer) vão entre `<dados>`. `conferir_rota` exige o mesmo conjunto de
chamados e urgentes primeiro: a 1ª violação volta ao modelo; a 2ª, falha ou demora → ordem pela regra (urgentes
primeiro, vizinho mais próximo) e motivos por regra; `decisor` = `regras-v1 (modelo falhou: ...)`. Sem chave ou
com `LLM_FAKE=1`: `regras-v1`. O que o código recusou fica em `travas` da rota.

## Simulado
Base (Terminal Campo Grande), equipes e chamados são SIMULADOS; `simulado: true` no Plano.

## Limitações
- Plano só em memória (some no restart). `decisor` é um só por plano: mostra a primeira falha, se houver.
- `refazer` reordena as mesmas paradas (a regra escolheu quais entram); não puxa adiadas.
- Distância em linha reta × 1,3, sem trânsito nem serviço de rotas.
