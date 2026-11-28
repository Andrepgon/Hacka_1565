# backend/app/rotas/ — agente de rotas das equipes (SIMULADO)

Depois do pós-dado: pega os chamados abertos e reabertos do 1746 SIMULADO e monta a rota de hoje de cada
equipe de órgão da Prefeitura, que o gestor aprova ou manda refazer. Equipes, base (Terminal Campo
Grande) e chamados são SIMULADOS. Este é o agente que existe no código; o Planejador e o Roteirizador do
cofre não foram implementados.

| Arquivo | O que faz |
|---|---|
| `agente.py` | Por regra: separa os chamados por equipe do órgão do protocolo (`app.protocolos`), tira o que não é de equipe da Prefeitura (COR, vias concedidas, concessionárias) e adia o que não cabe no turno. Pelo LLM: a ordem e o motivo de cada parada (ferramenta `propor_rota`, até 40 s por equipe). `conferir_rota` confere a proposta; na segunda recusa, falha ou demora, a ordem sai por `ordem_regra` (urgência, melhor horário, prazo, viagens de ônibus; a distância só desempata). `EstadoRotas` guarda o plano em memória. |
| `horario.py` | Regra, sem LLM: melhor horário de cada parada no turno 7h-16h SIMULADO, pela janela do serviço (`data/janelas_servico.csv`) e pela hora com menos ônibus no trecho (GTFS em `data/gtfs_impacto.json`); agenda e capacidade do turno pelo tempo. |
| `trajeto.py` | Caminho pelas ruas (base, paradas, base) com o OSRM; sem `ROTAS_ROTEADOR_URL`, o servidor público de demonstração. Se não responde, linha reta x 1,3, avisado em `trajeto_fonte`. |
| `static/rotas.html` | Página `/rotas` (também em iframe na aba Rotas do site): propõe, mostra o mapa e aprova ou refaz. |
| `__init__.py` | Marca o pacote. |

Quem usa: `api/rotas.py` (`POST /api/rotas/propor`, `GET /api/rotas`, `POST /api/rotas/{orgao}/aprovar`
e `/refazer`); o LLM só entra com chave e sem `LLM_FAKE`. O teto de 12 paradas por equipe é só de
segurança: o limite real é o tempo do turno.

Teste: `uv run pytest -q tests/test_rotas.py` (contrato `docs/contrato-rotas.exemplo.json`, travas, OSRM
ou linha reta, horário e turno). Contrato: `docs/contrato-rotas.md`. Estado e limites:
`Olho na Pista/Rotas/Estado do código do agente de rotas.md`.
