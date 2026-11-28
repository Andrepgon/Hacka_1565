# Contrato: agente de rotas ↔ página Rotas

Combinado em 28/11, ~16h. O backend devolve exatamente isto; a página lê exatamente isto. Mudou um campo: mude aqui
primeiro. Exemplo completo e válido em `docs/contrato-rotas.exemplo.json` (a página pode ser feita em cima dele).

## Rotas

| Método e rota | Faz |
|---|---|
| `POST /api/rotas/propor` | O agente monta as rotas de hoje a partir dos chamados abertos e reabertos do pós-dado. Corpo opcional `{"max_paradas_por_equipe": 12}` (teto de segurança; o limite real é o turno). Devolve o **Plano** |
| `GET /api/rotas` | O último Plano (ou `{"plano": null}`) |
| `POST /api/rotas/{orgao}/aprovar` | Marca a rota da equipe daquele órgão como aprovada. Corpo `{"quem": "..."}`. Devolve o Plano |
| `POST /api/rotas/{orgao}/refazer` | Pede outra rota para aquele órgão. Corpo `{"motivo": "texto livre do gestor"}`. Devolve o Plano |
| `GET /rotas` | A página |

## Plano (JSON)

```
{
  "dia": "2026-11-28",
  "gerado_em": "2026-11-28T16:05:00",
  "decisor": "llm:gpt-5.5" | "regras-v1" | "regras-v1 (modelo falhou: ...)",
  "simulado": true,
  "base": {"nome": "Terminal Campo Grande", "lat": -22.90155, "lon": -43.55537},
  "resumo": "3 rotas, 6 paradas, 23,2 km; 1 chamado com prazo estourado",
  "rotas": [
    {
      "orgao": "SECONSERVA",                       // sempre a sigla de app.protocolos
      "orgao_nome": "Secretaria Municipal de Conservação e Serviços Públicos",
      "equipe": "Equipe Seconserva",
      "cor": "#1f6feb",                            // cor fixa por órgão, para o mapa
      "status": "proposta" | "aprovada" | "refeita",
      "km": 4.6,
      "paradas": [
        {
          "ordem": 1,
          "chamado_id": "CH-0002",
          "protocolo_1746": "SIM-1746-000002",
          "servico": "Reparo de buraco, deformação ou afundamento na pista",
          "logradouro": "Estrada do Monteiro", "bairro": "Campo Grande",
          "lat": -22.90, "lon": -43.56,
          "prazo_em": "2026-12-07",                // pode ser null (ex.: árvore caída, COR)
          "prazo_texto": "6 dias úteis",
          "prazo_estourado": false,
          "reaberto": false,
          "viagens_dia": 1481,                     // GTFS real; pode ser null
          "motivo": "Primeiro porque ... e passam 1.481 viagens de ônibus por dia.",
          "melhor_horario": "10h–11h",             // regra: janela do serviço ∩ turno 7h–16h, hora com menos ônibus
          "onibus_hora": 37,                       // ônibus/h no trecho nessa hora (GTFS); pode ser null
          "ruidoso": true,                         // serviço com barulho: só a partir das 8h
          "duracao_min": 60,                       // duração estimada do serviço (janelas_servico.csv)
          "chegada": "9h10", "saida": "10h10",     // agenda da equipe, na ordem, com deslocamento entre paradas
          "fora_do_turno": false,                  // true se passa das 16h
          "horario_motivo": "Menos trânsito: 37 ônibus/h às 10h, contra 74/h às 7h (pico do trecho no turno)."
        }
      ],
      "travas": ["..."],                           // o que o código corrigiu na proposta do agente
      "minutos": 18,                               // tempo de deslocamento pelo roteador (null em linha reta)
      "trajeto": [[-43.555, -22.901], ...],        // [lon, lat] base → paradas → base, PELAS RUAS
      "trajeto_fonte": "ruas (OSRM sobre OpenStreetMap, respeita a mão das vias)" | "linha reta (roteador indisponível agora)",
      "aprovada_por": null
    }
  ],
  "adiadas": [ {"chamado_id": "CH-0004", "servico": "...", "orgao": "SECONSERVA", "motivo": "não cabe no turno de hoje (7h às 16h): terminaria às 17h10; prazo ainda dentro (01/12)"} ],
  "fora_da_prefeitura": [ {"chamado_id": "CH-0011", "servico": "...", "responsavel": "Light", "motivo": "fio da rede de energia"} ]
}
```

## Regras (código, nunca o LLM)
- Cada chamado vai para a equipe do **órgão do protocolo** (`app.protocolos.protocolo(subtipo)`); o LLM não muda órgão.
- Prazo estourado e reabertos vêm antes dos outros na mesma rota.
- Capacidade é **tempo**, não número fixo: cada equipe leva, pela prioridade, as paradas que cabem no turno 7h–16h
  (duração do serviço em `janelas_servico.csv` + deslocamento + 10 min de preparo). Depois da ordem final, o código
  adia o que terminaria depois das 16h (urgentes ficam, com `fora_do_turno`). `max_paradas_por_equipe` (padrão 12)
  é só teto de segurança. O que sai vai para `adiadas`, com motivo ("terminaria às 17h10").
- Trajeto e km: roteador OSRM (ruas do OpenStreetMap, perfil carro: respeita mão única e conversões proibidas),
  base → paradas na ordem → base. Sem roteador: linha reta × 1,3, e `trajeto_fonte` diz isso (a página avisa).
- Quando ir (regra, `app/rotas/horario.py`): turno 7h–16h (SIMULADO); janela por serviço em
  `backend/data/janelas_servico.csv` (urgente vai no começo; com barulho só a partir das 8h; regra do time, a confirmar);
  dentro da janela, a hora com menos ônibus no trecho (GTFS por hora). A ordem do dia segue o relógio.
- Tudo é SIMULADO (equipes, base, chamados).
