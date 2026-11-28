---
tags: [olho-na-pista, arquitetura, dados]
---

# Modelo de dados

Voltar para [[00 - Início]]. Estados do chamado em [[03 - Fluxo ponta a ponta]].

Nomes de campo em inglês, como no código. Todo registro que veio do simulador leva `simulated = true`.

## Event (sinal bruto)

| Campo | Tipo | Nota |
|---|---|---|
| `id` | str | |
| `source` | `citizen` / `bus_accel` / `bus_camera` | |
| `ts` | datetime UTC | |
| `lat`, `lon` | float | |
| `vehicle_id`, `route_short_name` | str? | só ônibus |
| `speed_kmh` | float? | só ônibus |
| `peak_z_g` | float? | pico vertical, só acelerômetro |
| `image_url` | str? | recorte da pista (sem rostos nem placas) |
| `simulated` | bool | aparece como selo na tela |

## Ticket (chamado)

| Campo | Tipo | Nota |
|---|---|---|
| `id` | str | |
| `status` | enum | `em_revisao`, `aberto`, `encaminhado`, `agendado`, `em_rota`, `reparado`, `verificado`, `reaberto`, `descartado` |
| `service` | str | nome do serviço do 1746 (ex.: "Reparo de buraco, deformação ou afundamento na pista") |
| `owner` | str | Seconserva, Lamsa, ViaRio, DNIT, concessionária de serviço |
| `street_code`, `street_name`, `neighborhood`, `street_hierarchy` | str | do trecho de logradouro oficial (`cl`, `completo`, `bairro`, `hierarquia`) |
| `lat`, `lon` | float | centro do agrupamento |
| `severity` | 1–5 | |
| `accident_risk` | bool | |
| `reports` | int | número de evidências |
| `first_source` | enum | quem achou primeiro: cidadão ou ônibus |
| `opened_at`, `due_at` | datetime | `due_at` = abertura + 6 dias úteis (ou 15, se concessionária) |
| `bus_impact` | obj | `{routes: [...], trips_per_day: n}` |
| `priority_score` | float | do [[Agente 2 - Planejador\|Planejador]] |
| `confidence` | float | da [[Agente 1 - Sentinela\|Sentinela]] |
| `reason` | str | uma frase: por que abriu, anexou, descartou ou encaminhou |

## Evidence

`ticket_id`, `event_id`, `kind` (foto, vibração, câmera, baixa da equipe), `summary`, `confidence`.

## Team (equipe)

`id`, `name`, `base_lat`, `base_lon`, `shift_start`, `shift_end`, `potholes_per_day`, `asphalt_t_per_day`.

## Schedule (agenda)

| Campo | Nota |
|---|---|
| `week`, `version` | uma versão nova a cada ajuste |
| `items` | `[{date, team_id, ticket_id}]` |
| `late` | chamados que não couberam, com a data prevista |
| `constraints` | restrições pedidas pelo gestor, já validadas |
| `status` | `proposed` / `approved` |
| `approved_by`, `approved_at` | |

## Route (rota)

`date`, `team_id`, `stops` (`[{ticket_id, order, eta, window_start, window_end, result}]`), `km_total`, `km_baseline`, `status`.

## Decision (auditoria)

| Campo | Nota |
|---|---|
| `id`, `kind` | `open_ticket`, `review_evidence`, `approve_schedule`, `approve_route`, `close_ticket`, `reopen` |
| `target_id` | chamado, agenda ou rota |
| `proposed_by` | agente e versão do prompt (`PROMPT_VERSION`), modelo usado |
| `proposal_summary` | o que o agente propôs |
| `outcome` | `confirm`, `cancel`, `adjust`, `auto` |
| `who`, `when`, `note` | humano que decidiu (ou `auto`) e o motivo |

Ver também: [[Decisões humanas e auditoria]].
