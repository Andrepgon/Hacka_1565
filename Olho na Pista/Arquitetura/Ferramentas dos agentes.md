---
tags: [olho-na-pista, arquitetura, ferramentas]
---

# Ferramentas dos agentes

Voltar para [[00 - Início]].

Todas seguem o contrato dos templates: `async def nome(args: ModeloPydantic, ctx: ToolContext) -> ToolResult`, registradas com `@tool(description=...)`. A descrição e os campos **são o prompt** da ferramenta. `run_tool` nunca levanta: erro e timeout voltam ao modelo como `status="error"`. A saída visual vai em `display` (`points`, `table`, `cards`).

## Catálogo

| Ferramenta | Agente | O que faz | Fonte | Quem decide |
|---|---|---|---|---|
| `reverse_geocode_street` | Sentinela | lat/lon → trecho de logradouro (`cl`, nome, bairro, hierarquia) | ArcGIS da Prefeitura (`CadLog/Trechos_Logradouros`), com cache | código |
| `check_road_jurisdiction` | Sentinela | Via municipal, concedida, federal ou estadual + serviço do 1746 + prazo | lista de `cl` concedidos + camada do DNIT (SNV) + regras | código |
| `find_nearby_tickets` | Sentinela, Roteirizador | Chamados abertos num raio | banco do produto | código |
| `cluster_vibration_events` | Sentinela | Agrupa picos de ônibus distintos perto de um ponto | eventos | código |
| `classify_road_image` | Sentinela | É buraco? tipo, gravidade, pista ou calçada, sinal de concessionária | `call_model` com visão, saída estruturada | LLM (com limiar em código) |
| `known_false_positives` | Sentinela | O ponto é quebra-molas, trilho, junta ou tampão já conhecido? | lista curada pelas revisões | código |
| `bus_impact` | Planejador, Roteirizador | Linhas e viagens por dia (ou por hora) no trecho | GTFS (`shapes`, `trips`, `frequencies`) | código |
| `business_days` | Planejador | Prazo em dias úteis, com feriados do Rio | calendário local | código |
| `score_tickets` | Planejador | Pontuação com os pesos visíveis | chamados + `bus_impact` | código |
| `plan_schedule` | Planejador | Agenda por equipe e por dia, com atrasos | chamados + equipes + restrições | código |
| `optimize_routes` | Roteirizador | Ordem das paradas com janelas (OR-Tools) | agenda + matriz de distâncias | código |
| `distance_matrix` | Roteirizador | Matriz de tempo e distância | OSRM (demo) ou linha reta × fator | código |

## Regras

- **Entrada externa vai cercada.** O texto do cidadão e qualquer conteúdo de fora entram no prompt dentro de `<dados>…</dados>`, como dado e nunca como instrução.
- **Saída do LLM é validada.** `classify_road_image` devolve um modelo pydantic (ex.: `is_pothole: bool`, `severity: int 1..5`, `surface: "pista" | "calcada"`, `utility_work_signs: bool`, `confidence: float`). Fora do formato, vira erro e o caso vai para revisão.
- **Teto de custo.** Imagem reduzida antes da chamada e no máximo uma chamada de visão por evento. O `TURN_BUDGET_USD` do template vale para o chat.
- **Testes sem rede.** Cada ferramenta tem teste com dados locais (recorte de logradouros, GTFS reduzido) e LLM falso roteirizado.

## Exemplos de consulta já verificados

Trecho de logradouro a partir de um ponto (raio de 30 m):

```
https://pgeo3.rio.rj.gov.br/arcgis/rest/services/CadLog/Trechos_Logradouros/FeatureServer/0/query?geometry=-43.1775,-22.9035&geometryType=esriGeometryPoint&inSR=4326&spatialRel=esriSpatialRelIntersects&distance=30&units=esriSRUnit_Meter&outFields=cl,completo,bairro,hierarquia&returnGeometry=false&resultRecordCount=3&f=json
```
Devolveu `cl: 061929`, "Rua do Ouvidor", Centro, hierarquia "Local".

Rodovias federais num retângulo (DNIT, camada `vgeo:vw_snv_rod`, versão `202610A`, campo `Administracao`):

```
https://servicos.dnit.gov.br/dnitgeo/geoserver/ows?service=WFS&version=1.0.0&request=GetFeature&typeName=vgeo:vw_snv_rod&outputFormat=application/json&maxFeatures=5&CQL_FILTER=Versao_SNV='202610A' AND BBOX(geom,-43.2475,-22.866,-43.2435,-22.862)
```
(codificar a URL antes de chamar). Devolveu os trechos 040BRJ1000 e 101BRJ3170.

Ver também: [[Fontes de dados]], [[Arquitetura técnica]].
