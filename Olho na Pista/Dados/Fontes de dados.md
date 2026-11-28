---
tags: [olho-na-pista, dados]
verificado_em: 2026-11-28
---

# Fontes de dados

Voltar para [[00 - Início]]. O que é real e o que é simulado em [[O que é real e o que é simulado]].

Legenda: ✅ verificado (abrimos e vimos dados) · 🟡 parcial (documentação vista, dado não consultado) · ❌ não encontrado.

## Geografia e responsáveis

| Fonte | Status | Para quê | Detalhe |
|---|---|---|---|
| Trechos de logradouros (ArcGIS da Prefeitura, `CadLog/Trechos_Logradouros`) | ✅ | Geocoding oficial: ponto → rua, bairro, hierarquia | Campos `cl`, `completo`, `bairro`, `hierarquia`. Não tem campo de jurisdição. Consulta em [[Ferramentas dos agentes]] |
| Códigos `cl` de vias especiais | ✅ | Regra de concessão | 273631 Av. Carlos Lacerda (Linha Amarela), 599159 Corredor Transolímpico, 087049 Av. Brasil, 089631 Rod. Presidente Dutra, 215483 Rod. Rio-Santos (BR-101) |
| DNIT, Sistema Nacional de Viação (WFS `vgeo:vw_snv_rod`) | ✅ | Trechos federais e concessões federais | Versão `202610A`. Campo `Administracao`: "Federal", "Concessão Federal", "Convênio Adm.Federal/Municipal" |
| Malha de rodovias estaduais (DER-RJ) | ❌ | Vias estaduais | Não achamos camada. O SNV rotula a Linha Vermelha como RJ-071/081 (estadual). Plano B: lista fixa de `cl` |

## Transporte

| Fonte | Status | Para quê | Detalhe |
|---|---|---|---|
| GTFS da SMTR | ✅ | Linhas e viagens por trecho (impacto no ônibus), janelas de pico | Local no repositório do desafio (`mobilidade/referencias/gtfs_schedule.zip`: `shapes`, `stops`, `trips`, `frequencies`, 494 linhas) e em `dados.mobilidade.rio/gtfs/schedule` (usar GET, o HEAD dá 404) |
| GPS histórico dos ônibus | ✅ | Trajetos reais para o simulador | Repositório do desafio: 3 sábados da rede inteira (`historico/`) e 5 linhas de exemplo (`exemplos/`) |
| GPS ao vivo (GTFS-RT, posições) | ✅ | Opcional na demo | `dados.mobilidade.rio/gtfs/realtime` (protobuf; 138 veículos na hora em que testamos) |

## 1746 e serviços

| Fonte | Status | Para quê | Detalhe |
|---|---|---|---|
| Catálogo de serviços do 1746 (API da Central de Ajuda) | ✅ | Lista fechada de serviços e nomes certos | 907 serviços. Inclui "Reparo de buraco, deformação ou afundamento na pista", "Reparo de buraco na calçada", "Fiscalização da manutenção da pavimentação da Linha Amarela", "Reposição de Grelha ou Tampão" |
| Página do serviço de buraco (carioca.rio) | ✅ | Prazo e exclusões | 6 dias úteis, Seconserva. Concessionária: 15 dias úteis |
| Chamados históricos (BigQuery `datario.adm_central_atendimento_1746.chamado`) | 🟡 | Fila real para o Planejador; onde há reclamação de buraco | Esquema visto no repositório público de consultas da Prefeitura: `categoria`, `tipo`, `subtipo`, `latitude`, `longitude`, `id_logradouro`, `nome_unidade_organizacional`, `status`, `data_inicio`, `data_fim`, `data_alvo_finalizacao`, `dentro_prazo`, partição `data_particao`. Não consultado: precisa de conta Google (sandbox gratuito) |
| API para abrir chamado | ❌ | — | Não existe pública. Só o link de WhatsApp com texto preenchido |

## Imagens e sensores

| Fonte | Status | Para quê | Detalhe |
|---|---|---|---|
| RDD2022 (Univ. de Tóquio, desafio CRDDC 2022) | 🟡 | Fotos rotuladas para testar a Sentinela | 47.420 imagens de 6 países, com buracos e trincas. Licença divergente (CC BY 4.0 nos espelhos, CC BY-SA 4.0 em outros): conferir antes de usar. Arquivos grandes (o do Japão tem ~1 GB): baixar só uma amostra |
| Fotos do time | — | Fotos reais do Rio | Tirar perto do evento, sem rostos nem placas |
| Câmeras dos ônibus novos (Sistema RIO) | 🟡 | Fonte real futura da Sentinela | Exigidas no contrato (Anexo I.5 da SMTR): câmera frontal Full HD, traseira, pontos cegos. A API para a Prefeitura será especificada depois; não há acesso público. Ver [[Câmeras e sensores dos ônibus]] |
| Acelerômetro de ônibus | ❌ | — | Fora da telemetria mínima do contrato. Gerado pelo simulador. Ver [[O que é real e o que é simulado]] |

## Roteamento

| Fonte | Status | Detalhe |
|---|---|---|
| OSRM (servidor de demonstração) | 🟡 | Sem garantia, uso pesado proibido, pode sair do ar. Só para poucas chamadas na demo |
| Linha reta × fator de desvio | — | Plano B sem rede. Fator 1,4 é hipótese a calibrar |

> [!tip] Recortes
> Baixe uma vez e guarde em `backend/data/`: logradouros da área da demo, trechos federais do retângulo da cidade e GTFS reduzido às linhas usadas. O deploy não deve depender de serviço de fora na hora da demo.
