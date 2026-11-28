---
tags: [olho-na-pista, pre-dado, decisoes]
atualizado: 2026-11-28
---

# Decisões do pré-dado

Voltar para [[00 - Nascimento do dado]].

## Já decididas (rodada 1)

| # | Decisão |
|---|---|
| Fronteira | O pré-dado termina numa **linha no Postgres**, escrita em lote no fim do dia. Quem julga e manda para a Prefeitura é o pós-dado (LLM) |
| Fontes | Só o ônibus: câmera frontal, acelerômetro e GPS. **Sem foto do cidadão** |
| Q3 | Cerca de 20 tipos visíveis da rua, sem nada sobre pessoas nem placas de carro |
| Q4 | Sem tamanho ou gravidade do buraco |
| Q5 | Na vida real: vídeo do ônibus vai para a garagem no fim do dia e é lido por API (lote) |
| Q6 | Demo com **replay de viagem** simulado |
| Q7 | Agente com ferramentas e decisões explicadas |
| Repositório | O código fica **no mesmo repositório** (Hacka_1565), ao lado do cofre, criado a partir dos templates da base ([[Fluxo de trabalho com worktrees]]) |

## Em aberto (rodada 2) — com a recomendação

| # | Pergunta | Recomendação |
|---|---|---|
| Q8 | `subtipo_id` vem do catálogo do time? Corrigir buraco (6 dias úteis), semáforo (3 dias) e abrigo de ônibus (Conservação / concessão)? | Sim |
| Q9 | Nomes: Passagem, Captura, Evento de sinal, Detecção, Ocorrência (evitar "distúrbio", "problema", "ponto") | Sim |
| Q10 | Visão sem LLM: CLIP zero-shot (~20 frases) + RF-DETR para buraco (Apache-2.0), em CPU. Evitar `ultralytics` (AGPL) | Sim |
| Q11 | Imagens: rota na Av. Brasil com fotos reais de rua (KartaView, CC BY-SA) e quadros de problema inseridos; reserva: linha 867 com bancos abertos | Av. Brasil |
| Q12 | Semáforo pelo padrão de velocidade, usando semáforos do OpenStreetMap (ODbL; não há camada aberta da CET-Rio) | Incluir |
| Q13 | ~~Uma linha por ocorrência, atualizada todo dia~~ **Decidida pelo contrato do time:** `id` estável + `ocorrencias_historico` por dia, estados `nova`, `persistente`, `em_verificacao`, `sumiu`, `descartada` ([[Tabela ocorrencias (contrato pré → pós)]]) | Feito |
| Q14 | Postgres com PostGIS (Supabase) compartilhado; pré-dado dono de `ocorrencias`, `capturas`, `eventos_sinal` ([[Tabelas de evidência (capturas e eventos_sinal)]]); imagens só recorte borrado, de bancos abertos | Sim |
| Idioma | **Decidido:** português no padrão do Data Lake da Prefeitura (`id_veiculo`, `captura_datahora`, `simulado_indicador`), ver [[Sistemas da Prefeitura (stack)]] | Feito |
| Q15 | Registrar como decisões: (1) fronteira = linha no Postgres em lote; (2) pré-dado sem LLM | Sim |

## Fatos que sustentam as recomendações

- Não há imagem de rua aberta na Zona Oeste: KartaView e Panoramax têm zero fotos perto da Cesário de Melo, Estrada da Pedra e Estrada do Magarça. O Mapillary exige conta para checar.
- Há fotos abertas no Centro, em Copacabana e na Av. Brasil (Deodoro), no KartaView.
- Fotos de buraco do Brasil: conjunto RTK (Santa Catarina), 701 imagens, CC BY 4.0.
- Modelo de buraco com licença limpa: RF-DETR treinado no RDD2022, Apache-2.0.
- Não achamos camada aberta de semáforos do Rio. A CET-Rio cita 276 interseções e travessias semaforizadas só no módulo Centro.
