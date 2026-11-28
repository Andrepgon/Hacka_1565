# backend/data/

Dados lidos pelo backend.

| Arquivo | O que faz |
|---|---|
| `protocolos_prefeitura.csv` | Órgão, serviço e prazo por tipo de problema, com a fonte em cada linha (lido por `app.protocolos`). |
| `fontes/` | Cópia da Carta de Serviços usada como fonte. |
| `subtipos_catalogo.csv` | Catálogo aproximado de subtipos, usado pelo pré-dado. |
| `janelas_servico.csv` | Janelas de horário por serviço, usadas nas rotas. |
| `gtfs_impacto.json` | Viagens de ônibus por trecho, gerado por `scripts/gtfs_impacto.py` a partir do GTFS da SMTR. |
| `sim/` | **SIMULADO:** `mundo_padrao.json` (gabarito) e `rota.json` (trajeto da linha). |
| `imagens/` | `manifesto.json` do banco de imagens do simulador. |
